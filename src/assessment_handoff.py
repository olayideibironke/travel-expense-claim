"""Assessor-facing, replay-safe handoff for an EXISTING validated Challenge D run.

This does not alter source evidence or make approvals/payments. The submitted
main branch is unaffected; this tool is for the separate attempt-3 prep branch.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from collections import Counter

from src.process_claims import ROOT, RUN_ID, BATCHES, sha, write, validate

TARGET = ROOT / "artifacts" / "runs"
REQUIRED_COLUMNS = ("claim_id","revision","trip_id","status",
                    "allowed_cents","paid_cents","balance_cents","next_owner","reason")

def stable_id(*values):
    raw = "|".join(str(v) for v in values)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

def task_for_claim(claim):
    """Per-claim, per-cost independent repair tasks, without implied outreach."""
    claim_id=claim["claim_id"]
    rev=claim["revision"]
    tasks=[]
    for line in claim["lines"]:
        if line["status"] not in ("unresolved","discrepancy","return-incomplete"):
            continue
        cost=line["cost_id"]
        reason=line["reason"]
        reason_lower=reason.lower()
        if "fx" in reason_lower:
            evidence="Finance FX rate"
            owner="Finance"
        elif "cap" in reason_lower:
            evidence="Applicable destination cap"
            owner="Finance"
        elif "receipt" in reason_lower or "merchant" in reason_lower:
            evidence="Receipt and merchant settlement evidence"
            owner="Employee / Finance"
        elif "duplicate" in reason_lower or "multiple" in reason_lower:
            evidence="Claim-to-cost linkage and duplicate-payment reconciliation"
            owner="Finance"
        else:
            evidence="Source evidence for cost eligibility"
            owner="Travel Administration / Finance"
        tasks.append({
            "task_id":"EVID-"+stable_id(claim_id,cost,evidence),
            "claim_id":claim_id,"revision":rev,"cost_id":cost,
            "evidence_needed":evidence,"owner":owner,
            "reason":reason,
            "state":"open","source_ids":line.get("source_ids",[]),
            "dispatch_status":"not-dispatched",
            "note":"This is an internal proposed task, not a message sent to an employee."
        })
    status=claim["status"]
    if status in ("pending","held"):
        if not tasks or status=="pending":
            category="Human review or Finance reconciliation"
            tasks.append({
                "task_id":"REVIEW-"+stable_id(claim_id,"human-review"),
                "claim_id":claim_id,"revision":rev,"cost_id":None,
                "evidence_needed":category,
                "owner":claim.get("next_owner") or "Travel Administration",
                "reason":claim.get("reason") or status,
                "state":"open","source_ids":claim.get("decision_ids",[]),
                "dispatch_status":"not-dispatched",
                "note":"Owner to review source events; no approval or payment inferred."
            })
    return tasks

def queue_views(snapshots):
    active={}
    history=[]
    for stage,snapshot in enumerate(snapshots,1):
        current={}
        for claim in snapshot["claims"]:
            for task in task_for_claim(claim):
                if task["task_id"] in current:
                    raise ValueError("Duplicate stable task ID within one stage")
                current[task["task_id"]]=task
        newly=[current[k] for k in sorted(set(current)-set(active))]
        retained=[current[k] for k in sorted(set(current)&set(active))]
        resolved=[dict(active[k],state="resolved-by-subsequent-evidence",
                       closed_in_batch=snapshot["batch_id"])
                  for k in sorted(set(active)-set(current))]
        history.append({
            "batch_id":snapshot["batch_id"],"stage":stage,
            "opened":newly,"still_open":retained,"resolved":resolved,
            "open_task_count":len(current),
            "scope":"Independent tasks may close while other costs on the same claim remain open."
        })
        active=current
    return history,sorted(active.values(),key=lambda x:(x["claim_id"],x["cost_id"] or "",x["task_id"]))

def sources(srcmanifest,run_id):
    result=[]
    for x in srcmanifest["sources"]:
        status=x.get("availability")
        result.append({
            "source_id":x["source_id"],
            "path":x.get("path"),
            "source_version":x.get("original_modified_utc") or x.get("original_sha256"),
            "observed_sha256":x.get("sha256"),
            "original_sha256":x.get("original_sha256"),
            "original_drive_id":x.get("original_drive_id"),
            "read_status":"parsed-normalized-export" if status=="normalized-export" else status,
            "error":None if status in ("normalized-export","local") else "Source unavailable or unreadable"
        })
    return {
        "run_id":run_id,
        "parent_run_id":srcmanifest["run_id"],
        "source_version":srcmanifest.get("source_policy"),
        "case_clock":None,
        "case_clock_note":"The current source manifest has no separately declared official case clock; not inferred from execution time.",
        "sources":result
    }

def csv_content(claims):
    buf=io.StringIO(newline="")
    w=csv.DictWriter(buf,fieldnames=REQUIRED_COLUMNS,lineterminator="\n")
    w.writeheader()
    for c in sorted(claims,key=lambda x:x["claim_id"]):
        w.writerow({k:("" if c.get(k) is None else c[k]) for k in REQUIRED_COLUMNS})
    return buf.getvalue()

def report(final,views,active,source_status,run_id):
    stats=Counter(c["status"] for c in final["claims"])
    complete=[c for c in final["claims"] if c["status"]=="closed-reimbursed"]
    allowed_total=sum(c["allowed_cents"] for c in final["claims"] if c["allowed_cents"] is not None)
    paid_total=sum(c["paid_cents"] for c in final["claims"])
    known_balance=sum(c["balance_cents"] for c in final["claims"] if c["balance_cents"] is not None)
    unknown=sum(c["balance_cents"] is None for c in final["claims"])
    lines=[
        "# Challenge D — Alderbridge operations handoff",
        "",f"Run ID: \`{run_id}\` (preparatory branch; no new Tacitt attempt)",
        "",
        "## Completed work and amounts",
        "",
        f"- {len(final['claims'])} claim IDs evaluated against the original *synthetic exercise* records.",
        f"- {len(complete)} claims show a matched net Finance settlement and closure.",
        f"- Known allowed amount across claim states: **{allowed_total} EUR cents**; this is not all payable.",
        f"- Net Finance paid amount across claim states: **{paid_total} EUR cents**.",
        f"- Known outstanding balances across claim states: **{known_balance} EUR cents**; "
        f"**{unknown}** claims have unknown balances (do not treat unknown as zero).",
        f"- {len(final['requests'])} source-derived proposed/accepted/settled request records; "
        "a request is not automatically a payment.",
        f"- {len(final['travel_cancellations'])} travel or permit cancellation processes monitored independently.",
        "",
        "### Status breakdown", "",
        "| Status | Number |","|---|---:|"
    ]
    lines += [f"| {k} | {v} |" for k,v in sorted(stats.items())]
    lines += ["","## Source and replay safeguards","",
              "- \`sources.json\` records every original source identifier, local hash, and read status.",
              "- Four snapshots under \`batches/\` are chained and validated with the starter schema.",
              "- A re-run with the same inputs and run ID is byte-for-byte idempotent;",
              "  a changed output cannot overwrite a sealed batch without a *new* run ID.",
              "- Real submissions, approvals, refunds and notifications were not executed.",
              "- Case clock is unavailable in the current extracted manifest and is explicitly null, not today's date.",
              "","## Repair queue and partial updates","",
              f"- **{len(active)}** distinct, independently addressable proposed tasks remain open.",
              "- Task IDs are stable by claim, cost and evidence type. They are proposals only, not sent emails.",
              "- Supplying one cost's matching evidence can close that task while other cost tasks stay open.",
              "- Do not assume a disappearance from the queue means Finance paid; examine the new snapshot.",
              "",
              "| Batch | New tasks | Continuing tasks | Resolved tasks | Open after batch |",
              "|---|---:|---:|---:|---:|"]
    for v in views:
        lines.append(f"| {v['batch_id']} | {len(v['opened'])} | {len(v['still_open'])} | "
                     f"{len(v['resolved'])} | {v['open_task_count']} |")
    lines += ["","### Current work owners","",
              "| Task ID | Claim | Cost | Evidence needed | Owner | State |",
              "|---|---|---|---|---|---|"]
    for t in active:
        lines.append(f"| {t['task_id']} | {t['claim_id']} | {t['cost_id'] or '—'} | "
                     f"{t['evidence_needed']} | {t['owner']} | {t['state']} |")
    lines += ["","## Limitations and human authority","",
              "- These records belong to the fictional training case only.",
              "- Open tasks are not approval requests that were actually dispatched.",
              "- Financial closure is based on observed Finance events, not an instruction to pay.",
              "- Tacitt attempt 2 of 2 remains the graded submission; this branch is not submitted.",
              ""]
    return "\n".join(lines)

def store(path,data,allow_new=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    content=(json.dumps(data,indent=2,sort_keys=True,ensure_ascii=False)+"\n") if not isinstance(data,str) else data
    if path.exists():
        if path.read_text(encoding="utf-8")==content:
            return False
        if not allow_new:
            raise ValueError("Sealed artifact would change; choose a NEW run ID: "+str(path))
    path.write_text(content,encoding="utf-8")
    return True

def generate(run_id,root=ROOT,inputs=None,target=None):
    if not run_id or "/" in run_id or ".." in run_id:
        raise ValueError("Run ID must be stable and path-safe")
    sourcebase=Path(inputs) if inputs else root/"outputs"
    destination=Path(target) if target else root/"artifacts"/"runs"/run_id
    manifest=json.loads((sourcebase/"source-manifest.json").read_text(encoding="utf-8"))
    snapshots=[]
    previous=None
    schema=json.loads((root/"snapshot.schema.json").read_text(encoding="utf-8"))
    try:
        import jsonschema
    except ImportError as exc:
        raise RuntimeError("Install requirements.txt") from exc
    for stage,original in enumerate(BATCHES,1):
        path=sourcebase/(f"{stage:02d}-"+original+".json")
        snapshot=json.loads(path.read_text(encoding="utf-8"))
        snapshot["run_id"]=run_id
        snapshot["predecessor"]=previous
        outfile=destination/"batches"/(original+".json")
        jsonschema.Draft202012Validator(schema).validate(snapshot)
        store(outfile,snapshot)
        previous={"path":(Path("artifacts")/"runs"/run_id/"batches"/outfile.name).as_posix(),
                  "sha256":sha(outfile)}
        snapshots.append(snapshot)
    final=snapshots[-1]
    views,active=queue_views(snapshots)
    source_obj=sources(manifest,run_id)
    store(destination/"sources.json",source_obj)
    store(destination/"claims.csv",csv_content(final["claims"]))
    store(destination/"tasks.json",{
        "run_id":run_id,"batch_views":views,"current_open_tasks":active,
        "notes":"Task proposals only. Never assume any outreach or financial action was executed."
    })
    store(destination/"report.md",report(final,views,active,source_obj,run_id))
    return {"run_id":run_id,"path":str(destination),
            "claims":len(final["claims"]),"snapshots":len(snapshots),
            "current_tasks":len(active)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--run-id",default="challenge-d-attempt3-prep")
    p.add_argument("--target",type=Path)
    args=p.parse_args()
    print(json.dumps(generate(args.run_id,target=args.target),indent=2))

if __name__=="__main__":
    main()
