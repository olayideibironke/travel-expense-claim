"""Source-backed regression tests against the *synthetic* original case extracts.

Unlike the small hypothetical unit tests, these refer to the actual provided
Alderbridge exercise records and their original PDF/Sheet locations.
"""
import json
import tempfile
import unittest
from pathlib import Path
from src.process_claims import process, validate, ROOT, SOURCE_IDS

CASE = ROOT / "case-data"

class OriginalSyntheticCaseTests(unittest.TestCase):
    def test_all_original_source_records_and_arrival_batches(self):
        files = {name: json.loads((CASE / (name + ".json")).read_text(encoding="utf-8"))
                 for name in ("initial-claims", "claim-updates", "receipts", "registers")}
        self.assertEqual([len(x["events"]) for x in files.values()], [120, 7, 203, 864])
        for ix, (name, block) in enumerate(files.items()):
            self.assertIn("SYNTHETIC", block["_classification"])
            for e in block["events"]:
                self.assertEqual(e["source_ref"], SOURCE_IDS[ix])
                self.assertTrue(e["locator"])
                self.assertIn(e["arrival_batch"], (1,2,3,4))
        counts = {batch: sum(e["arrival_batch"] == batch
                             for block in files.values() for e in block["events"])
                  for batch in (1,2,3,4)}
        self.assertEqual(counts, {1: 1042, 2: 104, 3: 33, 4: 15})

    def test_source_backed_reconciliations_are_stable(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "results"
            report = process(CASE, output)
            self.assertEqual(report["claims"], 121)
            self.assertTrue(validate(output))
            snapshot = json.loads((output/"04-batch-04-final-resolutions.json").read_text())
            cases = {c["claim_id"]: c for c in snapshot["claims"]}
            for cid in ("C01", "C02", "C03", "C12", "C19", "C20", "C24", "C121"):
                with self.subTest(cid=cid):
                    self.assertEqual(cases[cid]["status"], "closed-reimbursed")
            self.assertEqual(cases["C19"]["revision"], 3)
            self.assertEqual(cases["C19"]["allowed_cents"], 8000)
            self.assertEqual(cases["C19"]["paid_cents"], 8000)
            self.assertEqual(cases["C121"]["allowed_cents"], 2000)
            self.assertEqual(cases["C121"]["paid_cents"], 2000)
            self.assertEqual(cases["C24"]["allowed_cents"], 5000)
            self.assertEqual(cases["C24"]["paid_cents"], 5000)
            reused = {c["cost_id"]: c for c in cases["C24"]["lines"]}
            self.assertEqual(reused["COST-03"]["status"], "excluded")
            self.assertEqual(reused["COST-24"]["status"], "supported")
            self.assertEqual(cases["C03"]["allowed_cents"], 20000)
            self.assertEqual(cases["C14"]["status"], "rejected")
            self.assertEqual(cases["C13"]["status"], "withdrawn")
            self.assertEqual(cases["C08"]["status"], "held")
            cancels = {c["cancellation_id"]: c for c in snapshot["travel_cancellations"]}
            self.assertEqual(set(cancels), {"TC018", "TC019", "TC121", "TC122"})
            self.assertTrue(all(c["status"] == "confirmed" for c in cancels.values()))
            self.assertEqual(cancels["TC122"]["financial_status"], "no-financial-effect")
            self.assertEqual(cancels["TC019"]["financial_status"], "resolved")
            finance = snapshot["admitted_event_ids"]
            self.assertTrue(finance)
            self.assertTrue(all(e.startswith("F-") for e in finance))
            self.assertTrue(all(not e.startswith("TC") for e in finance))
            self.assertEqual(len(snapshot["source_records"]), 1192)

if __name__ == "__main__":
    unittest.main()
