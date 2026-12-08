#!/usr/bin/env python3
"""Replay four consecutive Travel Claim evidence batches with strict provenance.

Only normalized real source exports placed in inputs/ are admitted. This does
not invent transactions, approvals, Finance status, caps or cancellation.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

try:
    from src.ledger import Ledger, issue
except ModuleNotFoundError:
    from ledger import Ledger, issue

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = "travel-claim-revision-2026-12"
BATCHES = [
    "batch-01-initial-claims",
    "batch-02-finance-and-cancellations",
    "batch-03-claim-revisions",
    "batch-04-final-resolutions",
]
SOURCE_ORDER = ["initial-claims", "claim-updates", "receipts", "registers"]
SOURCE_FILENAMES = [
    "Project D — Initial Claims.pdf",
    "Project D — Claim Updates.pdf",
    "Project D — Receipts.pdf",
    "Project D — Travel Registers",
]
SOURCE_SHA256 = ["b42a28754b1877363e1a25ed4fa1f3865915f44ec9995f7ed15fc9b6eefb08b7",
    "03c15787d18e2928457cd0164b573dc03a3baade0ed26a391ba79c73a568da3b",
    "4c3dc47f187ccc5cdd0112e18afaadd3b6363bbb4d96793205ef8f3d4c06fcc8",
    None]
SOURCE_IDS = [
    "13sRj6s_kMeP1hsYGstWWmfkb6SCN1YOS",
    "16829RwrGrMCK9oq5TnWuytFewGk_8xQP",
    "1Ynn1VLH-faRIy91xy95rOWwCBhy5mjjM",
    "1338nvKD6rgAdLgGRhYCMMlQyDNLK0sE8pvFWrZAaaxg",
]

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                    encoding="utf-8")

def display(path):
    path = Path(path)
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)

def source_catalog(inputs):
    paths = [
        ("policy", "source-inputs/Alderbridge_Travel_Reimbursement_Policy.pdf"),
        ("interview", "interviews/project-d-travel-expense-claim-20261125-2207.md"),
    ]
    result = []
    for source_id, local_path in paths:
        p = ROOT / local_path
        result.append({"source_id": source_id, "kind": "local-reference",
                       "path": local_path, "availability": "local" if p.is_file() else "missing",
                       "sha256": sha(p) if p.is_file() else None})
    for idx, name in enumerate(SOURCE_ORDER):
        p = inputs / (name + ".json")
        result.append({
            "source_id": name, "kind": "normalized-source-export",
            "original_title": SOURCE_FILENAMES[idx],
            "original_drive_id": SOURCE_IDS[idx],
            "original_sha256": SOURCE_SHA256[idx],
            "original_modified_utc": "2026-10-22T07:22:12.046Z" if name == "registers" else None,
            "path": display(p) if p.exists() else None,
            "availability": "normalized-export" if p.exists() else "metadata-only",
            "sha256": sha(p) if p.exists() else None,
            "note": "Extracted from original synthetic training-case Drive file; per-row page/tab locators are retained. Extract is not a byte-identical original."
        })
    return result

def load_batch(path, source_id):
    """Accept only a source-tagged batch; never infer unseen Drive contents."""
    if not path.is_file():
        return [], [issue("SRC-" + source_id, "Original source payload not available as a validated normalized export",
                          "Travel Administration / Finance",
                          "Retrieve the actual original binder/workbook and supply a source-located export")]
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return [], [issue("SRC-" + source_id, "Normalized source export is unreadable",
                          "Source owner", "Correct the JSON while preserving the original: " + type(exc).__name__)]
    if not isinstance(obj, dict) or obj.get("source_id") != source_id or not isinstance(obj.get("events"), list):
        return [], [issue("SRC-" + source_id, "Wrong source ID or missing events list",
                          "Source owner", "Use documented normalized source wrapper")]
    admitted = []
    errors = []
    for index, row in enumerate(obj["events"], 1):
        if not isinstance(row, dict) or not row.get("source_ref") or not row.get("locator"):
            errors.append(issue(source_id + ":" + str(index),
                                "Event lacks original source reference/page/sheet locator",
                                "Source owner", "Identify exact original binder/page/tab and row"))
        else:
            admitted.append((row, row["source_ref"], row["locator"]))
    return admitted, errors

def process(input_dir: Path, output_dir: Path) -> dict:
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    ledger = Ledger()
    chain = []
    predecessor = None
    extra_issues = []
    source_entries = source_catalog(input_dir)
    admitted_by_stage = {i: [] for i in range(1, 5)}
    # All four original source types can contain records arriving at different
    # times. File order does NOT equal business event arrival order.
    for src_index, source_id in enumerate(SOURCE_ORDER, 1):
        events, errors = load_batch(input_dir / (source_id + ".json"), source_id)
        extra_issues.extend(errors)
        for event, original_file_id, locator in events:
            expected_id = SOURCE_IDS[src_index-1]
            if input_dir.resolve() == (ROOT / "case-data").resolve() and original_file_id != expected_id:
                extra_issues.append(issue(event.get("event_id", source_id),
                    "Source locator does not bind to expected original Drive file",
                    "Travel Administration", "Verify original source ID and location"))
                continue
            stage = event.get("arrival_batch", src_index)
            if not isinstance(stage, int) or not (1 <= stage <= 4):
                extra_issues.append(issue(event.get("event_id", source_id),
                    "Missing or invalid arrival batch", "Source owner",
                    "Preserve recorded batch number from original evidence"))
                continue
            admitted_by_stage[stage].append((event, original_file_id, locator))
    for idx, batch in enumerate(BATCHES, 1):
        # For a given stage, rank trip/receipt/merchant/rates before
        # claims and review; all records remain in their original stage.
        priority = {"trip": 0, "fx": 1, "cap": 2, "receipt": 3,
                    "merchant": 4, "claim": 5, "review": 6,
                    "finance": 7, "cancellation": 8}
        events = sorted(admitted_by_stage[idx],
                        key=lambda x: (priority.get(x[0].get("type"), 10),
                                       0 if x[0].get("type") == "cancellation" and x[0].get("action") == "requested" else 1,
                                       x[0].get("event_id", "")))
        for row, original_file_id, locator in events:
            ledger.apply(row, original_file_id, locator)
        state = ledger.current()
        snapshot = {
            "schema_version": "travel-claim-snapshot/2",
            "run_id": RUN_ID,
            "batch_id": batch,
            "predecessor": predecessor,
            "source_binding": {"path": source_entries[0]["path"],
                               "sha256": source_entries[0]["sha256"] or "0"*64},
            "claims": state["claims"],
            "requests": state["requests"],
            "travel_cancellations": state["travel_cancellations"],
            "admitted_event_ids": state["admitted_event_ids"],
            "issues": state["issues"] + extra_issues,
            "source_events_admitted": [x["id"] for x in ledger.provenance],
            "source_records": ledger.provenance,
        }
        path = output_dir / (str(idx).zfill(2) + "-" + batch + ".json")
        write(path, snapshot)
        predecessor = {"path": display(path), "sha256": sha(path)}
        chain.append({"batch_id": batch, "path": display(path),
                      "sha256": sha(path), "admitted_record_count": len(ledger.provenance)})
    final = ledger.current()
    rows = final["claims"]
    with (output_dir / "claim-register.csv").open("w", encoding="utf-8", newline="") as f:
        keys = ["claim_id", "revision", "trip_id", "trip_revision", "status",
                "allowed_cents", "paid_cents", "balance_cents", "decision_ids",
                "next_owner", "reason"]
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        for claim in rows:
            writer.writerow({k: json.dumps(claim[k]) if isinstance(claim[k], list)
                             else ("" if claim[k] is None else claim[k]) for k in keys})
    write(output_dir / "exception-report.json", {
        "run_id": RUN_ID, "issues": final["issues"] + extra_issues,
        "cancellation_state": final["travel_cancellations"],
        "unresolved_claim_count": sum(x["status"] in ("pending", "held") for x in rows)
    })
    write(output_dir / "review-decisions.json", {
        "run_id": RUN_ID,
        "decisions": [
            {"event_id": r.get("event_id"), "claim_id": cid,
             "revision": r.get("revision"), "roles": r.get("roles", [r.get("role")]),
             "trip_revision": r.get("trip_revision"),
             "decision": r.get("decision"), "source_ref": r.get("source_ref"),
             "locator": r.get("locator")}
            for cid, approvals in ledger.approvals.items() for r in approvals
        ],
        "warning": "Only supplied review events are listed; no approvals inferred."
    })
    write(output_dir / "audit-evidence.json", {
        "run_id": RUN_ID,
        "policy": "POL-2026.2",
        "checks": [
            "case-sensitive source identity and revision tracking",
            "itemized receipt plus independently settled merchant payment",
            "two calendar-month submission deadline",
            "Finance FX at payment date and whole-line category cap",
            "version-scoped review decisions and Finance reconciliation",
            "separate trip/permit cancellation events and financial effects",
            "snapshot predecessor SHA-256 chain"
        ],
        "source_records": ledger.provenance,
        "admitted_record_count": len(ledger.provenance),
        "limitations": "Normalized source files are not original PDF or Google Drive evidence."
    })
    write(output_dir / "source-manifest.json", {
        "run_id": RUN_ID, "generated_by": "src/process_claims.py",
        "source_policy": "POL-2026.2", "sources": source_entries,
        "batches": chain,
        "limitations": [
            "The case-data/ extracts originate from the accessible synthetic training-case originals; this runner does not re-download them.",
            "Drive source IDs, original PDF hashes and exact per-record page or sheet-row locators are retained.",
            "No evidence may be inferred from a missing source or unadmitted event.",
            "No Finance request dispatched and no decision, payment or cancellation invented."
        ],
    })
    return {"run_id": RUN_ID, "source_events": len(ledger.provenance),
            "claims": len(rows), "batches": len(chain),
            "issues": len(final["issues"]) + len(extra_issues)}

def validate(output_dir):
    try:
        import jsonschema
    except ImportError as exc:
        raise RuntimeError("Install requirements.txt for validation") from exc
    contract = json.loads((ROOT / "snapshot.schema.json").read_text())
    previous = None
    for idx, batch in enumerate(BATCHES, 1):
        p = Path(output_dir) / (str(idx).zfill(2) + "-" + batch + ".json")
        value = json.loads(p.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator(contract).validate(value)
        if value["predecessor"] != previous:
            raise ValueError("Incorrect predecessor linkage: " + p.name)
        previous = {"path": display(p), "sha256": sha(p)}
    manifest = json.loads((Path(output_dir) / "source-manifest.json").read_text())
    for entry in manifest["batches"]:
        p = next((p for p in Path(output_dir).glob("*.json") if p.name == Path(entry["path"]).name), None)
        if p is None or sha(p) != entry["sha256"]:
            raise ValueError("Manifest snapshot hash mismatch")
    return True

def main():
    p=argparse.ArgumentParser(description="Alderbridge Challenge D source-grounded batch processor")
    p.add_argument("--inputs", type=Path, default=ROOT/"case-data")
    p.add_argument("--outputs", type=Path, default=ROOT/"outputs")
    p.add_argument("--validate", action="store_true")
    args=p.parse_args()
    if args.validate:
        print(json.dumps({"valid": validate(args.outputs)}))
    else:
        print(json.dumps(process(args.inputs, args.outputs), indent=2))

if __name__ == "__main__":
    main()
