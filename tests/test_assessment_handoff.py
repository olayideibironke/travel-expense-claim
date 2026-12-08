"""Validate exact assessment handoff and stable independent repair tasks."""
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from src.assessment_handoff import generate, queue_views, task_for_claim
from src.process_claims import ROOT

class HandoffTests(unittest.TestCase):
    def test_replay_preserves_sealed_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"prepared"
            one=generate("audit-test",target=path)
            initial={p.relative_to(path).as_posix():p.read_bytes()
                     for p in path.rglob("*") if p.is_file()}
            two=generate("audit-test",target=path)
            later={p.relative_to(path).as_posix():p.read_bytes()
                   for p in path.rglob("*") if p.is_file()}
            self.assertEqual(initial,later)
            self.assertEqual(one["claims"],121)
            self.assertEqual(two["snapshots"],4)
            self.assertEqual(len([x for x in initial if x.startswith("batches/")]),4)
            manifest=json.loads((path/"sources.json").read_text())
            self.assertEqual(manifest["case_clock"],None)
            lines=list(csv.DictReader(io.StringIO((path/"claims.csv").read_text())))
            self.assertEqual(len(lines),121)
            self.assertEqual(list(lines[0]),[
                "claim_id","revision","trip_id","status","allowed_cents",
                "paid_cents","balance_cents","next_owner","reason"])
            tasks=json.loads((path/"tasks.json").read_text())
            self.assertEqual(len(tasks["batch_views"]),4)
            self.assertTrue(tasks["current_open_tasks"])
            self.assertIn("## Repair queue", (path/"report.md").read_text())

    def test_distinct_cost_tasks_are_independent(self):
        sample={
            "claim_id":"TEST","revision":2,"status":"held",
            "next_owner":"Finance","reason":"Needs evidence",
            "decision_ids":[],
            "lines":[
                {"cost_id":"COST-A","status":"unresolved","reason":"Missing Finance FX rate","source_ids":["SRC-A"]},
                {"cost_id":"COST-B","status":"unresolved","reason":"Missing destination cap","source_ids":["SRC-B"]}
            ]
        }
        tasks=task_for_claim(sample)
        self.assertEqual(len(tasks),2)
        self.assertNotEqual(tasks[0]["task_id"],tasks[1]["task_id"])
        self.assertEqual({x["owner"] for x in tasks},{"Finance"})
        updated=dict(sample,lines=[sample["lines"][0],
                                   dict(sample["lines"][1],status="supported",
                                        allowed_cents=2000)])
        remaining=task_for_claim(updated)
        self.assertEqual([x["task_id"] for x in remaining],[tasks[0]["task_id"]])
        self.assertTrue(all(x["dispatch_status"]=="not-dispatched" for x in tasks))

    def test_finance_request_not_payment(self):
        final=json.loads((ROOT/"outputs"/"04-batch-04-final-resolutions.json").read_text())
        claim={x["claim_id"]:x for x in final["claims"]}
        self.assertEqual(claim["C03"]["status"],"closed-reimbursed")
        self.assertEqual(claim["C24"]["lines"][0]["allowed_cents"],0)
        self.assertEqual(claim["C12"]["paid_cents"],7000)

if __name__=="__main__":
    unittest.main()
