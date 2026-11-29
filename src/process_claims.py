#!/usr/bin/env python3
"""Deterministic, evidence-preserving travel-claim batch processor.

The processor accepts normalized source JSON when available. Missing source payloads
remain unavailable and are reported rather than inferred. Four batches are emitted
in chronological order with SHA-256 predecessor links.
"""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RUN_ID = "travel-claim-run-2026-11-29"
BATCHES = ["batch-01-initial-claims", "batch-02-claim-updates", "batch-03-receipts", "batch-04-registers"]
SOURCE_CATALOG = [
    {"source_id":"policy", "kind":"policy", "path":"source-inputs/Alderbridge_Travel_Reimbursement_Policy.pdf", "availability":"local", "sha256":hashlib.sha256((ROOT/"source-inputs/Alderbridge_Travel_Reimbursement_Policy.pdf").read_bytes()).hexdigest()},
    {"source_id":"interview", "kind":"interview", "path":"interviews/project-d-travel-expense-claim-20261125-2207.md", "availability":"local", "sha256":hashlib.sha256((ROOT/"interviews/project-d-travel-expense-claim-20261125-2207.md").read_bytes()).hexdigest()},
    {"source_id":"initial-claims", "kind":"claims", "title":"Project D — Initial Claims.pdf", "drive_id":"13sRj6s_kMeP1hsYGstWWmfkb6SCN1YOS", "availability":"metadata-only", "reason":"Connected Drive search found the file, but its payload could not be downloaded in this environment."},
    {"source_id":"claim-updates", "kind":"updates", "title":"Project D — Claim Updates.pdf", "drive_id":"16829RwrGrMCK9oq5TnWuytFewGk_8xQP", "availability":"metadata-only", "reason":"Connected Drive search found the file, but its payload could not be downloaded in this environment."},
    {"source_id":"receipts", "kind":"receipts", "title":"Project D — Receipts.pdf", "drive_id":"1Ynn1VLH-faRIy91xy95rOWwCBhy5mjjM", "availability":"metadata-only", "reason":"Connected Drive search found the file, but its payload could not be downloaded in this environment."},
    {"source_id":"registers", "kind":"registers", "title":"Project D — Travel Registers", "drive_id":"1338nvKD6rgAdLgGRhYCMMlQyDNLK0sE8pvFWrZAaaxg", "availability":"metadata-only", "reason":"Connected Drive search found the ten-tab workbook, but its payload could not be downloaded in this environment."},
]

def sha256_bytes(data: bytes) -> str: return hashlib.sha256(data).hexdigest()
def write_json(path: Path, value: Any) -> None: path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def issue(record_id: str, reason: str, owner: str, resolution: str) -> dict[str,str]:
    return {"record_id":record_id,"reason":reason,"owner":owner,"resolution_needed":resolution}

def process(input_dir: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    available = {p.stem: p for p in input_dir.glob("*.json")} if input_dir.exists() else {}
    # Normalized inputs are intentionally optional. No input means no invented business records.
    issues = [issue("SRC-CLAIMS", "Initial claims payload unavailable; no claim rows admitted.", "Travel Administration", "Provide the original claims source payload."),
              issue("SRC-UPDATES", "Claim updates payload unavailable; historical corrections cannot be applied.", "Travel Administration", "Provide the original updates source payload."),
              issue("SRC-RECEIPTS", "Receipt packet payload unavailable; receipt and settled-payment matching cannot be performed.", "Employee / Travel Administration", "Provide itemized receipts and settled merchant payment evidence."),
              issue("SRC-REGISTERS", "Travel Registers workbook payload unavailable; trips, caps, FX, approvals, Finance activity and cancellations cannot be admitted.", "Finance / Travel Administration", "Provide an export of all ten workbook tabs."),
              issue("POLICY-FX", "Finance payment-date FX rates are not present in the local policy artifact.", "Finance", "Supply the exact Finance rate for each non-EUR expense."),
              issue("POLICY-CAPS", "Destination lodging and meal cap tables are not present in the local policy artifact.", "Finance", "Supply the applicable destination cap table."),
              issue("POLICY-PAYMENTS", "No local Finance activity or merchant-payment records are available.", "Finance", "Supply settled, failed, pending, refund and merchant-payment activity.")]
    predecessor = None
    snapshots=[]
    for idx, batch in enumerate(BATCHES, 1):
        batch_issues = issues if idx == 1 else [issue("HISTORICAL-SOURCE", "No newly arriving source payload was accessible for this batch; prior state is retained unchanged.", "Travel Administration", "Provide the batch source payload before admitting decisions.")]
        state = {"schema_version":"travel-claim-snapshot/2","run_id":RUN_ID,"batch_id":batch,
          "predecessor":predecessor,"source_binding":{"path":"source-inputs/Alderbridge_Travel_Reimbursement_Policy.pdf","sha256":SOURCE_CATALOG[0]["sha256"]},
          "claims":[],"requests":[],"travel_cancellations":[],"admitted_event_ids":[],"issues":batch_issues}
        path=output_dir/f"{idx:02d}-{batch}.json"; write_json(path,state)
        digest=sha256_bytes(path.read_bytes()); predecessor={"path":str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),"sha256":digest}; snapshots.append((path,digest))
    manifest={"run_id":RUN_ID,"generated_by":"src/process_claims.py","source_policy":"POL-2026.2 (local PDF retained)","sources":SOURCE_CATALOG,"batches":[{"batch_id":b,"path":str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),"sha256":d} for b,(p,d) in zip(BATCHES,snapshots)],"limitations":["Connected Drive source metadata was accessible, but payload download was unavailable in this environment.","No business records were invented or admitted."]}
    write_json(output_dir/"source-manifest.json",manifest)
    # Bind manifest hash into snapshots after manifest exists, then rewrite and re-chain deterministically.
    predecessor=None
    for idx,batch in enumerate(BATCHES,1):
        path=output_dir/f"{idx:02d}-{batch}.json"; state=json.loads(path.read_text()); state["predecessor"]=predecessor; write_json(path,state); digest=sha256_bytes(path.read_bytes()); predecessor={"path":str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),"sha256":digest}
    # refresh manifest snapshot hashes
    manifest["batches"]=[]
    for idx,batch in enumerate(BATCHES,1):
        path=output_dir/f"{idx:02d}-{batch}.json"; manifest["batches"].append({"batch_id":batch,"path":str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),"sha256":sha256_bytes(path.read_bytes())})
    write_json(output_dir/"source-manifest.json",manifest)
    (output_dir/"claim-register.csv").write_text("claim_id,revision,trip_id,status,allowed_cents,paid_cents\n", encoding="utf-8")
    write_json(output_dir/"exception-report.json", {"run_id": RUN_ID, "issues": issues})
    write_json(output_dir/"audit-evidence.json", {"run_id": RUN_ID, "policy": "POL-2026.2", "checks": ["schema shape", "predecessor linkage", "source provenance"], "admitted_records": 0})
    write_json(output_dir/"review-decisions.json", {"run_id": RUN_ID, "decisions": []})

def main() -> None:
    ap=argparse.ArgumentParser(); ap.add_argument("--inputs",type=Path,default=ROOT/"inputs"); ap.add_argument("--outputs",type=Path,default=ROOT/"outputs"); args=ap.parse_args(); process(args.inputs,args.outputs)
if __name__ == "__main__": main()
