"""Deterministic, fail-closed travel reimbursement evaluation.

Inputs are explicitly normalized source exports, not made-up case records.
This module never dispatches payments, approves claims or closes trips.
All money is integer minor units (cents); FX uses Decimal, half-up rounding.
"""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json

CATEGORIES = {"lodging", "meals", "transport", "conference"}
REVIEW_ORDER = ("budget-owner", "supervisor", "director")
FINANCE_EVENT_TYPES = {"settled", "refund", "failed", "pending"}
CANCELLATION_ACTIONS = {"requested", "confirmed"}


def issue(record_id, reason, owner, resolution):
    return {
        "record_id": str(record_id), "reason": str(reason),
        "owner": str(owner), "resolution_needed": str(resolution)
    }


def exact_cents(amount):
    """Convert decimal money units to integer cents without floating point."""
    try:
        value = Decimal(str(amount))
        if not value.is_finite() or value < 0:
            raise ValueError("Money must be finite and nonnegative")
        return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Invalid currency amount") from exc


def fx_convert_cents(amount_cents, rate):
    try:
        ratio = Decimal(str(rate))
        if ratio <= 0 or not ratio.is_finite():
            raise ValueError("Invalid Finance FX rate")
        return int((Decimal(amount_cents) * ratio).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, TypeError) as exc:
        raise ValueError("Invalid Finance FX rate") from exc


def months_after(original, months=2):
    """Calendar months, using end-of-month clamping."""
    year = original.year + (original.month - 1 + months) // 12
    month = (original.month - 1 + months) % 12 + 1
    import calendar
    day = min(original.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def parse_date(value):
    if not value:
        raise ValueError("Missing date")
    return date.fromisoformat(str(value)[:10])


def source_key(kind, data):
    if kind == "claim":
        return data.get("claim_id"), int(data.get("revision", 0))
    if kind == "trip":
        return data.get("trip_id"), int(data.get("revision", 0))
    return data.get("id") or data.get("event_id") or data.get("cost_id") or data.get("record_id")


class Ledger:
    def __init__(self):
        self.trips = {}
        self.claim_versions = defaultdict(dict)
        self.receipts = {}
        self.merchant = {}
        self.fx = {}
        self.caps = {}
        self.approvals = defaultdict(list)
        self.finance = []
        self.cancellations = {}
        self.events_seen = set()
        self.issues = []
        self.provenance = []
        self.cancellation_event_ids = set()

    def apply(self, event, source_id, locator):
        """Capture every row, rejecting duplicate/conflicting IDs without overwriting."""
        kind = event.get("type")
        eid = event.get("event_id") or event.get("id")
        if not eid:
            self.issues.append(issue(source_id, "Record has no stable event ID",
                                     "Travel Administration", "Provide event identity"))
            return
        if eid in self.events_seen:
            self.issues.append(issue(eid, "Duplicate event ID; record ignored",
                                     "Source owner", "Resolve duplicate or conflicting event"))
            return
        self.events_seen.add(eid)
        provenance = {"id": eid, "kind": kind, "source_id": source_id, "locator": locator}
        self.provenance.append(provenance)
        if kind == "trip":
            tid = event.get("trip_id")
            rev = event.get("revision")
            if not tid or not isinstance(rev, int) or rev < 1:
                self.issues.append(issue(eid, "Invalid trip identity/revision", "Travel Administration",
                                         "Provide original trip revision"))
            elif tid in self.trips and self.trips[tid]["revision"] >= rev:
                self.issues.append(issue(eid, "Stale trip revision", "Travel Administration", "Resolve trip revision order"))
            else:
                self.trips[tid] = dict(event)
        elif kind == "claim":
            cid, rev = event.get("claim_id"), event.get("revision")
            if not cid or not isinstance(rev, int) or rev < 1:
                self.issues.append(issue(eid, "Invalid claim identity/revision", "Travel Administration",
                                         "Provide the claim revision"))
            elif rev in self.claim_versions[cid]:
                self.issues.append(issue(eid, "Claim revision already exists", "Travel Administration",
                                         "Compare both versions"))
            else:
                self.claim_versions[cid][rev] = dict(event)
        elif kind in ("receipt", "merchant"):
            cost = event.get("cost_id")
            key = (event.get("claim_id"), cost)
            if not key[0] or not key[1]:
                self.issues.append(issue(eid, "Receipt/payment lacks claim/cost ID",
                                         "Employee / Finance", "Provide exact case-sensitive identifiers"))
            else:
                target = self.receipts if kind == "receipt" else self.merchant
                target.setdefault(key, []).append(dict(event))
        elif kind == "fx":
            key = (event.get("currency"), event.get("date"))
            self.fx[key] = dict(event)
        elif kind == "cap":
            key = (event.get("destination"), event.get("category"))
            self.caps[key] = dict(event)
        elif kind == "review":
            self.approvals[event.get("claim_id")].append(dict(event))
        elif kind == "finance":
            self.finance.append(dict(event))
        elif kind == "cancellation":
            self._cancellation(event)
        else:
            self.issues.append(issue(eid, "Unknown event type: " + str(kind), "Source owner",
                                     "Supply an event supported by the normalized format"))

    def _cancellation(self, event):
        cid = event.get("cancellation_id")
        action = event.get("action")
        if not cid or action not in CANCELLATION_ACTIONS:
            self.issues.append(issue(event.get("event_id"), "Malformed travel cancellation",
                                     "Travel Administration", "Supply valid ID and action"))
            return
        prior = self.cancellations.get(cid)
        if action == "requested":
            if prior:
                self.issues.append(issue(cid, "Repeated cancellation initiation", "Travel Administration",
                                         "Resolve event identity"))
                return
            if not event.get("trip_id") or not isinstance(event.get("trip_revision"), int):
                self.issues.append(issue(cid, "Cancellation missing trip revision", "Travel Administration",
                                         "Confirm original trip identity"))
                return
            self.cancellations[cid] = {
                "cancellation_id": cid, "target_type": "permit" if event.get("permit_id") else "trip",
                "trip_id": event["trip_id"], "trip_revision": event["trip_revision"],
                "permit_id": event.get("permit_id"),
                "permit_revision": event.get("permit_revision"),
                "status": "requested", "admitted_cancellation_event_ids": [event["event_id"]],
                "requested_at": event.get("timestamp"), "confirmed_at": None,
                "effective_at": None, "affected_claim_ids": [], "original_request_ids": [],
                "financial_status": "unresolved",
                "next_owner": "Travel Administration",
                "reason": "Requested; confirmation and financial resolution still pending",
                "issue_record_ids": []
            }
            if event.get("permit_id") and not isinstance(event.get("permit_revision"), int):
                self.issues.append(issue(cid, "Permit cancellation lacks revision",
                                         "Travel Administration", "Verify target permit revision"))
                del self.cancellations[cid]
        else:
            if not prior:
                self.issues.append(issue(cid, "Orphan confirmation without original request",
                                         "Travel Administration", "Supply initiation event"))
                return
            if prior["status"] == "confirmed":
                self.issues.append(issue(cid, "Duplicate confirmation", "Travel Administration",
                                         "Resolve sequence"))
                return
            if not event.get("timestamp") or not event.get("effective_at"):
                self.issues.append(issue(cid, "Confirmation missing timestamps",
                                         "Travel Administration", "Supply confirmed/effective time"))
                return
            prior["status"] = "confirmed"
            prior["confirmed_at"] = event["timestamp"]
            prior["effective_at"] = event["effective_at"]
            prior["admitted_cancellation_event_ids"].append(event["event_id"])
            prior["reason"] = "Confirmed travel/permit cancellation; Finance obligations assessed separately"

    def _line(self, claim, cost, trip):
        cid, cost_id = claim["claim_id"], cost.get("cost_id")
        src = [claim["event_id"]]
        issues = []
        def missing(why):
            return {"cost_id": str(cost_id or "unknown"), "source_ids": src,
                    "status": "unresolved", "allowed_cents": None, "reason": why}
        if not cost_id or cost.get("category") not in CATEGORIES:
            return missing("Unknown cost ID or category requires Finance clarification")
        receipts = self.receipts.get((cid, cost_id), [])
        payments = self.merchant.get((cid, cost_id), [])
        matching_receipt = [r for r in receipts if r.get("itemized") is True and
                            r.get("employee_id") == claim.get("employee_id") and
                            r.get("trip_id") == claim.get("trip_id") and
                            r.get("currency") == cost.get("currency") and
                            r.get("gross_cents") == cost.get("gross_cents")]
        matching_payment = [p for p in payments if p.get("status") == "settled" and
                            p.get("employee_id") == claim.get("employee_id") and
                            p.get("trip_id") == claim.get("trip_id") and
                            p.get("currency") == cost.get("currency") and
                            p.get("gross_cents") == cost.get("gross_cents")]
        if not matching_receipt or not matching_payment:
            return missing("Requires matching itemized receipt AND independently settled merchant payment")
        src += [matching_receipt[0]["event_id"], matching_payment[0]["event_id"]]
        if trip is None:
            return missing("Trip/permission evidence unavailable")
        try:
            first = parse_date(cost.get("first_submitted_at") or claim.get("submitted_at"))
            trip_end = parse_date(trip.get("ended_at"))
            if first > months_after(trip_end):
                return {"cost_id": cost_id, "source_ids": src, "status": "excluded",
                        "allowed_cents": 0, "reason": "First submission after two-calendar-month policy deadline"}
        except ValueError:
            return missing("Trip end or first submission date not established")
        gross = cost.get("gross_cents")
        if not isinstance(gross, int) or gross < 0:
            return missing("Gross amount must be verified integer minor units")
        if cost["category"] in ("meals", "lodging"):
            cap = self.caps.get((trip.get("destination"), cost["category"]))
            if not cap or cap.get("currency") != cost.get("currency"):
                return missing("Finance destination cap missing or wrong currency")
            if not isinstance(cap.get("cap_cents"), int) or not isinstance(cost.get("units"), int) or cost["units"] < 1:
                return missing("Finance cap or eligible night/day count unverified")
            gross = min(gross, cap["cap_cents"] * cost["units"])
        ccy = cost.get("currency")
        if ccy != "EUR":
            rate = self.fx.get((ccy, cost.get("paid_at")))
            if not rate:
                return missing("Missing exact Finance FX rate on merchant payment date")
            try:
                gross = fx_convert_cents(gross, rate.get("eur_per_unit"))
            except ValueError:
                return missing("Invalid Finance-provided FX rate")
        return {"cost_id": cost_id, "source_ids": src, "status": "supported",
                "allowed_cents": gross, "reason": "Itemized receipt and settled merchant payment matched; policy calculations applied"}

    def current(self):
        claims, requests = [], []
        issues = list(self.issues)
        finance_ids = []
        for cid, versions in sorted(self.claim_versions.items()):
            claim = versions[max(versions)]
            trip = self.trips.get(claim.get("trip_id"))
            # Preserve earliest recorded submission for a cost across claim
            # revisions; a later correction never resets the filing clock.
            normalized_costs = []
            for cost in claim.get("costs", []):
                cost = dict(cost)
                if not cost.get("first_submitted_at"):
                    dates = []
                    for historic in versions.values():
                        for old in historic.get("costs", []):
                            if old.get("cost_id") == cost.get("cost_id"):
                                value = old.get("first_submitted_at") or historic.get("submitted_at")
                                if value:
                                    dates.append(str(value))
                    if dates:
                        cost["first_submitted_at"] = min(dates)
                normalized_costs.append(cost)
            lines = [self._line(claim, c, trip) for c in normalized_costs]
            if not lines:
                issues.append(issue(cid, "Claim has no expense lines", "Employee", "Submit itemized costs"))
            unresolved = [x for x in lines if x["status"] == "unresolved"]
            supported = [x["allowed_cents"] for x in lines if x["status"] == "supported"]
            allowed = sum(supported) if lines and not unresolved else None
            rev = claim["revision"]
            triprev = trip["revision"] if trip else claim.get("trip_revision", 1)
            if not isinstance(triprev, int) or triprev < 1:
                triprev = 1
            is_international = bool(trip and trip.get("international"))
            permit = bool(trip and trip.get("permission_approved") is True)
            if is_international and not permit:
                issues.append(issue(cid, "International travel requires advance permission or Finance exception",
                                    "Finance", "Supply version-scoped Finance eligibility exception"))
            reviews = [
                r for r in self.approvals[cid]
                if r.get("revision") == rev
                and r.get("trip_revision") == triprev
                and r.get("decision") == "approved"
            ]
            decision_ids = [r["event_id"] for r in reviews]
            accepted = {r.get("role") for r in reviews}
            needed = set(REVIEW_ORDER[:2])
            if allowed is not None and allowed > 100000:
                needed.add("director")
            current_approvals = needed <= accepted
            cancellation = [c for c in self.cancellations.values() if c["trip_id"] == claim.get("trip_id")
                            and c["status"] == "confirmed"]
            approval_barrier = is_international and not permit
            request_id = "REQ-" + cid + "-v" + str(rev)
            matched_finance = [e for e in self.finance if e.get("request_id") == request_id and
                               e.get("event_type") in FINANCE_EVENT_TYPES]
            prior_finance = [
                e for e in self.finance
                if str(e.get("request_id", "")).startswith("REQ-" + cid + "-v")
                and e.get("request_id") != request_id
                and e.get("event_type") in ("settled", "refund")
            ]
            paid = 0
            for e in matched_finance:
                if e["event_type"] in ("settled", "refund"):
                    money = e.get("amount_cents")
                    if isinstance(money,int) and money>=0:
                        paid += money if e["event_type"]=="settled" else -money
                        finance_ids.append(e["event_id"])
                    else:
                        issues.append(issue(e.get("event_id"), "Finance event amount invalid",
                                            "Finance", "Correct ledger amount"))
            hold = (allowed is None or approval_barrier or bool(cancellation))
            if hold:
                status = "held"
            elif not current_approvals:
                status = "pending"
            elif paid == allowed and any(e.get("event_type") == "settled" for e in matched_finance):
                status = "closed-reimbursed"
            else:
                status = "ready"
            if cancellation:
                status = "held" if paid == 0 else "pending"
            if prior_finance:
                issues.append(issue(cid, "Finance history exists on a superseded claim revision",
                                    "Finance", "Reconcile older requests before accepting a revised obligation"))
                status = "held"
            if paid < 0:
                issues.append(issue(cid, "Finance refunds exceed documented settlements",
                                    "Finance", "Resolve net-negative payment ledger"))
                status = "held"
            if paid > 0 and not current_approvals:
                issues.append(issue(cid, "Observed Finance payment without current revision approvals",
                                    "Finance", "Investigate/resolve out-of-sequence payment"))
            if paid > 0 and allowed is not None and paid != allowed:
                issues.append(issue(cid, "Finance net settlement differs from authorized entitlement",
                                    "Finance", "Reconcile partial/overpayment/refund events"))
            if unresolved:
                issues.append(issue(cid, "One or more costs lack required evidence", "Employee / Finance",
                                    "Supply exact receipt, payment, cap or FX proof"))
            balance = allowed-paid if allowed is not None else None
            claims.append({
                "claim_id": cid, "revision": rev, "trip_id": claim.get("trip_id") or "unmatched",
                "trip_revision": triprev, "status": status, "lines": lines,
                "allowed_cents": allowed, "paid_cents": max(0,paid), "balance_cents": balance,
                "decision_ids": decision_ids, "next_owner": "Finance" if status == "ready" else "Travel Administration",
                "reason": "Derived from currently admitted source events; no approvals or payment inferred"
            })
            if status in ("ready","closed-reimbursed") and allowed is not None:
                requests.append({
                    "request_id": request_id, "claim_id": cid, "revision": rev,
                    "amount_cents": allowed, "payee": claim.get("employee_id") or "UNVERIFIED",
                    "currency": "EUR", "status": "settled" if status=="closed-reimbursed" else "proposed",
                    "decision_ids": decision_ids
                })
        cancellations = []
        for item in self.cancellations.values():
            copy = dict(item)
            copy["affected_claim_ids"] = sorted([x["claim_id"] for x in claims if x["trip_id"]==item["trip_id"]])
            copy["original_request_ids"] = sorted([x["request_id"] for x in requests if x["claim_id"] in copy["affected_claim_ids"]])
            if copy["status"]=="confirmed" and not copy["original_request_ids"]:
                copy["financial_status"] = "no-financial-effect"
            cancellations.append(copy)
        return {
            "claims": claims, "requests": requests, "travel_cancellations": cancellations,
            "admitted_event_ids": sorted(set(finance_ids)), "issues": issues
        }
