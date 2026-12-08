"""Isolated synthetic workflow tests: these are NOT Alderbridge source records."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from src.ledger import Ledger, exact_cents, fx_convert_cents
from src.process_claims import process, validate

BATCHES = ("initial-claims", "claim-updates", "receipts", "registers")

def source_event(event, source):
    return dict(event, source_ref="SYNTHETIC-TEST-" + source,
                locator="test fixture row; not real source evidence")

def generate(input_path, grouped):
    input_path.mkdir(parents=True, exist_ok=True)
    for source in BATCHES:
        data = {"source_id": source, "_classification": "SYNTHETIC UNIT TEST, NOT BUSINESS EVIDENCE",
                "events": [source_event(event, source) for event in grouped.get(source, [])]}
        (input_path / (source + ".json")).write_text(json.dumps(data), encoding="utf-8")


class ClaimSimulationTests(unittest.TestCase):
    def records(self):
        return {
            "initial-claims": [
                {"event_id": "TRIP-1", "type": "trip", "trip_id": "T1", "revision": 1,
                 "ended_at": "2026-09-01", "destination": "Dublin",
                 "international": False},
                {"event_id": "CLAIM-1", "type": "claim", "claim_id": "C1", "revision": 1,
                 "trip_id": "T1", "employee_id": "EMP-1", "submitted_at": "2026-09-09",
                 "costs": [{"cost_id": "COST-1", "category": "lodging", "gross_cents": 30000,
                            "currency": "USD", "units": 2, "paid_at": "2026-09-01"}]},
            ],
            "receipts": [
                {"event_id": "REC-1", "type": "receipt", "claim_id": "C1",
                 "cost_id": "COST-1", "itemized": True,
                 "employee_id": "EMP-1", "trip_id": "T1",
                 "gross_cents": 30000, "currency": "USD"},
                {"event_id": "MERCHANT-1", "type": "merchant", "claim_id": "C1",
                 "cost_id": "COST-1", "status": "settled",
                 "employee_id": "EMP-1", "trip_id": "T1",
                 "gross_cents": 30000, "currency": "USD", "paid_at": "2026-09-01"},
            ],
            "registers": [
                {"event_id": "APP-0", "type": "review", "claim_id": "C1",
                 "revision": 1, "trip_revision": 1, "role": "administration", "decision": "approved"},
                {"event_id": "CAP-1", "type": "cap", "destination": "Dublin",
                 "category": "lodging", "cap_cents": 10000, "currency": "USD"},
                {"event_id": "FX-1", "type": "fx", "currency": "USD",
                 "date": "2026-09-01", "eur_per_unit": "0.90"},
                {"event_id": "APP-1", "type": "review", "claim_id": "C1",
                 "revision": 1, "trip_revision": 1, "role": "budget-owner", "decision": "approved"},
                {"event_id": "APP-2", "type": "review", "claim_id": "C1",
                 "revision": 1, "trip_revision": 1, "role": "supervisor", "decision": "approved"},
            ],
        }

    def test_progressive_four_batches_and_fx_caps(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ins, out = root / "inputs", root / "outputs"
            generate(ins, self.records())
            result = process(ins, out)
            self.assertEqual(result["batches"], 4)
            self.assertTrue(validate(out))
            stage1 = json.loads((out / "01-batch-01-initial-claims.json").read_text())
            self.assertEqual(stage1["claims"][0]["status"], "held")
            final = json.loads((out / "04-batch-04-final-resolutions.json").read_text())
            claim = final["claims"][0]
            self.assertEqual(claim["allowed_cents"], 18000)
            self.assertEqual(claim["paid_cents"], 0)
            self.assertEqual(claim["status"], "ready")
            self.assertEqual(len(final["requests"]), 1)
            self.assertEqual(final["requests"][0]["status"], "proposed")
            self.assertEqual(final["admitted_event_ids"], [])
            with (out / "claim-register.csv").open(newline="") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 1)

    def test_real_settlement_required_for_closure(self):
        ledger = Ledger()
        groups = self.records()
        groups["registers"].append({
            "event_id": "PAYMENT-1", "type": "finance",
            "request_id": "REQ-C1-v1", "event_type": "settled", "amount_cents": 18000
        })
        for source in BATCHES:
            for e in groups.get(source, []):
                ledger.apply(e, "SYNTHETIC", source)
        outcome = ledger.current()
        self.assertEqual(outcome["claims"][0]["status"], "closed-reimbursed")
        self.assertEqual(outcome["claims"][0]["balance_cents"], 0)
        self.assertEqual(outcome["admitted_event_ids"], ["PAYMENT-1"])

    def test_claim_revision_invalidates_previous_review(self):
        ledger=Ledger()
        groups=self.records()
        groups["claim-updates"]=[{
            "event_id": "CLAIM-2", "type": "claim", "claim_id": "C1",
            "revision": 2, "trip_id": "T1", "employee_id": "EMP-1",
            "submitted_at": "2026-09-10", "costs": groups["initial-claims"][1]["costs"]
        }]
        for source in BATCHES:
            for e in groups.get(source, []):
                ledger.apply(e, "SYNTHETIC", source)
        outcome=ledger.current()
        self.assertEqual(outcome["claims"][0]["revision"], 2)
        self.assertEqual(outcome["claims"][0]["status"], "pending")
        self.assertEqual(outcome["claims"][0]["decision_ids"], [])

    def test_orphan_cancellation_does_not_change_finance(self):
        ledger=Ledger()
        ledger.apply({
            "event_id": "CANCEL-CONFIRM", "type": "cancellation",
            "cancellation_id": "CAN1", "action": "confirmed",
            "timestamp": "2026-09-12T10:00:00Z",
            "effective_at": "2026-09-15T00:00:00Z"
        }, "SYNTHETIC", "row1")
        self.assertEqual(ledger.current()["travel_cancellations"], [])
        self.assertIn("Orphan confirmation", str(ledger.current()["issues"]))

    def test_requested_cancellation_stays_independent(self):
        ledger=Ledger()
        ledger.apply({
            "event_id": "CANCEL-REQUEST", "type": "cancellation",
            "cancellation_id": "CAN1", "action": "requested",
            "trip_id": "T1", "trip_revision": 1,
            "timestamp": "2026-09-12T10:00:00Z"
        }, "SYNTHETIC", "row1")
        state=ledger.current()
        self.assertEqual(state["travel_cancellations"][0]["status"], "requested")
        self.assertEqual(state["travel_cancellations"][0]["financial_status"], "unresolved")
        self.assertEqual(state["admitted_event_ids"], [])

    def test_money_conversion_is_exact(self):
        self.assertEqual(exact_cents("120.35"), 12035)
        self.assertEqual(fx_convert_cents(101, "0.90"), 91)


if __name__=="__main__":
    unittest.main()
