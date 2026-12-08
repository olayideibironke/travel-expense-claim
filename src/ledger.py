"""Fail-closed, source-located travel claim reconciliation for the synthetic Alderbridge case.

Normalised records retain original Drive file IDs and PDF page / Sheet row locators.
No event is a production request, approval, or payment instruction.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import calendar

CATEGORIES = {"lodging", "meals", "transport", "conference"}
REVIEW_ORDER = ("administration", "budget-owner", "supervisor", "director")
FINANCE_EVENT_TYPES = {"accepted", "dispatched", "settled", "refund", "failed",
                       "retry_authorized", "cancellation_requested", "cancelled",
                       "adjustment", "resolution", "pending"}
CANCELLATION_ACTIONS = {"requested", "confirmed"}

def issue(record_id, reason, owner, resolution):
    return {"record_id": str(record_id), "reason": str(reason), "owner": str(owner),
            "resolution_needed": str(resolution)}

def exact_cents(amount):
    try:
        d = Decimal(str(amount))
        if not d.is_finite() or d < 0:
            raise ValueError("money must be finite and nonnegative")
        return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (ValueError, TypeError, InvalidOperation) as exc:
        raise ValueError("Invalid currency amount") from exc

def fx_convert_cents(amount_cents, rate):
    try:
        r = Decimal(str(rate))
        if not r.is_finite() or r <= 0:
            raise ValueError("rate must be positive")
        return int((Decimal(amount_cents) * r).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP))
    except (ValueError, TypeError, InvalidOperation) as exc:
        raise ValueError("Invalid Finance FX rate") from exc

def months_after(value, months=2):
    year = value.year + (value.month - 1 + months) // 12
    month = (value.month - 1 + months) % 12 + 1
    return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))

def parse_date(value):
    if not value:
        raise ValueError("missing date")
    return date.fromisoformat(str(value)[:10])

def roles(row):
    if row.get("roles") is not None:
        return [str(x).replace("_", "-") for x in row["roles"]]
    return [str(row.get("role", "")).replace("_", "-")]

class Ledger:
    def __init__(self):
        self.trips = {}
        self.claim_versions = defaultdict(dict)
        self.receipts = defaultdict(list)
        self.merchant = defaultdict(list)
        self.fx = {}
        self.caps = {}
        self.approvals = defaultdict(list)
        self.permit_reviews = defaultdict(list)
        self.finance = []
        self.cancellations = {}
        self.events_seen = set()
        self.issues = []
        self.provenance = []
        self.audit_flags = []

    def apply(self, event, source_id, locator):
        kind = event.get("type")
        eid = event.get("event_id")
        if not eid:
            self.issues.append(issue(source_id, "Record lacks stable event ID",
                                     "Source owner", "Supply exact source event identity"))
            return
        if eid in self.events_seen:
            self.issues.append(issue(eid, "Repeated event delivery; event ignored",
                                     "Source owner", "Confirm harmless replay or investigate conflict"))
            return
        self.events_seen.add(eid)
        self.provenance.append({"id": eid, "kind": kind, "source_id": source_id,
                                "locator": locator, "arrival_batch": event.get("arrival_batch")})
        if kind == "trip":
            tid, rev = event.get("trip_id"), event.get("revision")
            if not tid or not isinstance(rev, int) or rev < 1:
                self.issues.append(issue(eid, "Invalid trip revision", "Travel Administration",
                                         "Confirm trip identity and revision"))
            elif tid in self.trips and rev <= self.trips[tid]["revision"]:
                self.issues.append(issue(eid, "Duplicate or stale trip revision",
                                         "Travel Administration", "Compare prior trip versions"))
            else:
                self.trips[tid] = dict(event)
        elif kind == "claim":
            cid, rev = event.get("claim_id"), event.get("revision")
            if not cid or not isinstance(rev, int) or rev < 1:
                self.issues.append(issue(eid, "Invalid claim revision", "Travel Administration",
                                         "Supply original claim and revision"))
            elif rev in self.claim_versions[cid]:
                self.issues.append(issue(eid, "Conflicting claim revision", "Travel Administration",
                                         "Resolve version before review"))
            else:
                self.claim_versions[cid][rev] = dict(event)
        elif kind in ("receipt", "merchant"):
            cost_id = event.get("cost_id")
            if not cost_id or not event.get("employee_id") or not event.get("trip_id"):
                self.issues.append(issue(eid, "Expense evidence lacks cost/employee/trip identity",
                                         "Employee / Finance", "Provide case-sensitive matching IDs"))
            else:
                (self.receipts if kind == "receipt" else self.merchant)[cost_id].append(dict(event))
        elif kind == "fx":
            self.fx[(event.get("currency"), event.get("date"))] = dict(event)
        elif kind == "cap":
            self.caps[(event.get("destination"), event.get("category"), event.get("currency"))] = dict(event)
        elif kind == "review":
            subject = event.get("subject_type", "claim")
            if subject == "claim":
                self.approvals[event.get("claim_id")].append(dict(event))
            elif subject == "permit":
                self.permit_reviews[event.get("permit_id") or event.get("subject_id")].append(dict(event))
            else:
                self.issues.append(issue(eid, "Unrecognized review subject",
                                         "Travel Administration", "Clarify review subject"))
        elif kind == "finance":
            if event.get("event_type") not in FINANCE_EVENT_TYPES:
                self.issues.append(issue(eid, "Unknown Finance activity type",
                                         "Finance", "Confirm Finance event semantic"))
            else:
                self.finance.append(dict(event))
        elif kind == "cancellation":
            self._cancellation(event)
        else:
            self.issues.append(issue(eid, "Unknown normalized event type " + str(kind),
                                     "Source owner", "Revisit source mapping"))

    def _cancellation(self, e):
        cid, action = e.get("cancellation_id"), e.get("action")
        if not cid or action not in CANCELLATION_ACTIONS:
            self.issues.append(issue(e.get("event_id"), "Malformed travel cancellation",
                                     "Travel Administration", "Supply process ID and legal action"))
            return
        prior = self.cancellations.get(cid)
        if action == "requested":
            if prior:
                self.issues.append(issue(cid, "Repeated cancellation initiation",
                                         "Travel Administration", "Reconcile delivered IDs"))
                return
            target = e.get("target_type") or ("permit" if e.get("permit_id") else "trip")
            if target not in ("permit", "trip") or not e.get("trip_id") or not isinstance(e.get("trip_revision"), int):
                self.issues.append(issue(cid, "Invalid cancellation target/trip revision",
                                         "Travel Administration", "Resolve cancellation initiation"))
                return
            if target == "permit" and (not e.get("permit_id") or not isinstance(e.get("permit_revision"), int)):
                self.issues.append(issue(cid, "Permit cancellation lacks permit revision",
                                         "Travel Administration", "Supply permit ID/revision"))
                return
            if not e.get("timestamp"):
                self.issues.append(issue(cid, "Cancellation initiation has no timestamp",
                                         "Travel Administration", "Supply recorded request time"))
                return
            self.cancellations[cid] = {
                "cancellation_id": cid, "target_type": target,
                "trip_id": e["trip_id"], "trip_revision": e["trip_revision"],
                "permit_id": e.get("permit_id"), "permit_revision": e.get("permit_revision"),
                "status": "requested", "admitted_cancellation_event_ids": [e["event_id"]],
                "requested_at": e["timestamp"], "confirmed_at": None, "effective_at": None,
                "affected_claim_ids": [], "original_request_ids": [],
                "financial_status": "unresolved", "next_owner": "Travel Administration",
                "reason": "Initiation recorded; no Finance reversal inferred",
                "issue_record_ids": []
            }
        else:
            if prior is None:
                self.issues.append(issue(cid, "Orphan confirmation without initiation",
                                         "Travel Administration", "Provide original initiation"))
                return
            if prior["status"] == "confirmed":
                self.issues.append(issue(cid, "Duplicate cancellation confirmation",
                                         "Travel Administration", "Investigate replay"))
                return
            if (e.get("trip_id") != prior["trip_id"] or e.get("trip_revision") != prior["trip_revision"]
                or e.get("permit_id") != prior["permit_id"] or e.get("target_type", prior["target_type"]) != prior["target_type"]
                or e.get("initiation_event_id", prior["admitted_cancellation_event_ids"][0])
                   != prior["admitted_cancellation_event_ids"][0]):
                self.issues.append(issue(cid, "Cancellation confirmation target/initiation mismatch",
                                         "Travel Administration", "Resolve original references"))
                return
            if not e.get("timestamp") or not e.get("effective_at"):
                self.issues.append(issue(cid, "Confirmation lacks confirmed/effective time",
                                         "Travel Administration", "Supply both timestamps"))
                return
            prior.update(status="confirmed", confirmed_at=e["timestamp"], effective_at=e["effective_at"],
                         next_owner="Finance", reason="Cancellation confirmed; Finance resolution separately required")
            prior["admitted_cancellation_event_ids"].append(e["event_id"])

    def _review_state(self, events, revision, trip_revision, needed):
        """Only the latest qualifying human decision per role is effective."""
        latest = {}
        for row in events:
            if row.get("revision") != revision:
                continue
            if row.get("trip_revision") not in (trip_revision, None):
                continue
            for role in roles(row):
                if role:
                    latest[role] = row
        approved = {role for role, row in latest.items()
                    if row.get("decision") in ("approved", "approve")}
        rejected = [role for role, row in latest.items() if row.get("decision") in ("reject", "rejected")]
        returned = [role for role, row in latest.items() if row.get("decision") in ("return", "returned")]
        ids = list(dict.fromkeys(row["event_id"] for role, row in latest.items() if role in approved))
        return needed <= approved, rejected, returned, ids

    def _permit_ok(self, trip):
        if not trip or not trip.get("international"):
            return True
        if trip.get("permission_approved") is True:
            return True
        permit_id = trip.get("permit_id")
        if not permit_id:
            return False
        needed = set(REVIEW_ORDER[:3])
        if (trip.get("estimate_cents") or 0) > 100000:
            needed.add("director")
        permitted, rejected, returned, _ = self._review_state(
            self.permit_reviews[permit_id], trip.get("permit_revision"),
            trip.get("revision"), needed)
        if not permitted or rejected or returned:
            return False
        first_commit = trip.get("first_committed_at")
        if first_commit:
            for e in self.permit_reviews[permit_id]:
                if e.get("decision") in ("approve", "approved") and e.get("decision_time"):
                    try:
                        if parse_date(e["decision_time"]) > parse_date(first_commit):
                            return False
                    except ValueError:
                        return False
        return True

    def _line(self, claim, cost, trip):
        cost_id = cost.get("cost_id")
        src = [claim["event_id"]]
        def line(status, amount, reason):
            return {"cost_id": str(cost_id or "unknown"),
                    "source_ids": list(dict.fromkeys(src)),
                    "status": status, "allowed_cents": amount, "reason": reason}
        if not cost_id:
            return line("unresolved", None, "Missing cost reference")
        receipts = self.receipts.get(cost_id, [])
        payments = self.merchant.get(cost_id, [])
        def match(x):
            return (x.get("employee_id") == claim.get("employee_id")
                    and x.get("trip_id") == claim.get("trip_id")
                    and x.get("currency") == cost.get("currency")
                    and x.get("gross_cents") == cost.get("gross_cents"))
        rmatch = [r for r in receipts if r.get("itemized") is True and match(r)
                  and (not cost.get("receipt_id") or r.get("receipt_id") == cost.get("receipt_id"))]
        pmatch = [m for m in payments if m.get("status") == "settled" and match(m)
                  and (not cost.get("receipt_id") or m.get("receipt_id") == cost.get("receipt_id"))]
        if not rmatch or not pmatch:
            return line("unresolved", None, "Requires matching itemized receipt and settled merchant transaction")
        receipt, merchant = rmatch[0], pmatch[0]
        src += [receipt["event_id"], merchant["event_id"]]
        category = cost.get("category") or receipt.get("category")
        if category == "personal":
            return line("excluded", 0, "Personal expense; not reimbursable")
        if category not in CATEGORIES:
            return line("unresolved", None, "Unknown category requires Finance decision")
        if trip is None or claim.get("trip_revision") not in (None, trip.get("revision")):
            return line("unresolved", None, "Trip record or referenced trip revision not verified")
        try:
            first = parse_date(cost.get("first_submitted_at") or claim.get("submitted_at"))
            end = parse_date(trip.get("ended_at"))
        except ValueError:
            return line("unresolved", None, "First submission or trip end date unavailable")
        exception = claim.get("finance_exception") or {}
        covered = (exception.get("covered_issues") or "").lower()
        if first > months_after(end) and "late" not in covered:
            return line("excluded", 0, "First submission after the two-calendar-month policy deadline")
        gross = cost.get("gross_cents")
        if not isinstance(gross, int) or gross < 0:
            return line("unresolved", None, "Invalid original line amount")
        if exception.get("cost_id") == cost_id and exception.get("allowed_cents") is not None:
            if exception.get("officer") and str(exception.get("revision")) == str(claim.get("revision")):
                gross = min(gross, exception["allowed_cents"])
                src.append(claim["event_id"])
        if category in ("lodging", "meals"):
            cap = self.caps.get((trip.get("destination"), category, cost.get("currency")))
            units = cost.get("units") or receipt.get("units")
            if not cap or not isinstance(cap.get("cap_cents"), int) or not isinstance(units, int) or units < 1:
                return line("unresolved", None, "Missing matching destination/day/night Finance cap")
            try:
                rate_day = parse_date(merchant.get("paid_at") or receipt.get("issued_at"))
                if not (parse_date(cap.get("effective_from") or "1900-01-01") <= rate_day <=
                        parse_date(cap.get("effective_to") or "2999-12-31")):
                    return line("unresolved", None, "No effective cap on purchase date")
            except ValueError:
                return line("unresolved", None, "Cap effective date not established")
            src.append(cap["event_id"])
            gross = min(gross, cap["cap_cents"] * units)
        if cost.get("currency") != "EUR":
            rate = self.fx.get((cost.get("currency"), merchant.get("paid_at")))
            if rate is None:
                return line("unresolved", None, "Missing exact Finance FX rate at settled merchant payment date")
            try:
                gross = fx_convert_cents(gross, rate.get("eur_per_unit"))
                src.append(rate["event_id"])
            except ValueError:
                return line("unresolved", None, "Invalid Finance-supplied rate")
        return line("supported", gross, "Matched itemized receipt and merchant settlement; limits and FX verified")

    def current(self):
        claims, requests = [], []
        issues = list(self.issues)
        admitted_finance_ids = []
        historical_cost_use = defaultdict(set)
        for cid, versions in self.claim_versions.items():
            active = versions[max(versions)]
            for cost in active.get("costs", []):
                historical_cost_use[cost.get("cost_id")].add(cid)
        for cid, versions in sorted(self.claim_versions.items()):
            claim = versions[max(versions)]
            rev, trip = claim["revision"], self.trips.get(claim.get("trip_id"))
            trip_rev = trip["revision"] if trip else (claim.get("trip_revision") or 1)
            normal_costs = []
            for cost in claim.get("costs", []):
                cost = dict(cost)
                history = [str(z.get("first_submitted_at") or rec.get("submitted_at"))
                           for rec in versions.values() for z in rec.get("costs", [])
                           if z.get("cost_id") == cost.get("cost_id")
                           and (z.get("first_submitted_at") or rec.get("submitted_at"))]
                if history:
                    cost["first_submitted_at"] = min(history)
                normal_costs.append(cost)
            lines = [self._line(claim, cost, trip) for cost in normal_costs]
            for line in lines:
                if len(historical_cost_use[line["cost_id"]]) > 1:
                    earlier = set(claim.get("related_earlier_claims") or [])
                    if earlier and historical_cost_use[line["cost_id"]] & earlier:
                        line.update(status="excluded", allowed_cents=0,
                                    reason="Already claimed under explicitly linked earlier claim; do not reimburse twice")
                    elif any(
                        cid in (rec.get("related_earlier_claims") or [])
                        for other_cid, prior in self.claim_versions.items() if other_cid != cid
                        for rec in (prior[max(prior)],)
                        if any(c.get("cost_id") == line["cost_id"] for c in rec.get("costs", []))
                    ):
                        # The earlier, independently settled claim retains its
                        # own entitlement. Only the linked later claim excludes
                        # the overlapping cost.
                        pass
                    else:
                        line.update(status="unresolved", allowed_cents=None,
                                    reason="Expense appears in multiple current claims without a verified related-claim reference")
            unresolved = [x for x in lines if x["status"] == "unresolved"]
            allowed = sum(x["allowed_cents"] for x in lines) if lines and not unresolved else None
            if not lines:
                issues.append(issue(cid, "Claim contains no costs", "Employee", "Supply original expense lines"))
            if unresolved:
                issues.append(issue(cid, "One or more expenses cannot be verified", "Employee / Finance",
                                    "Resolve each line's exact source evidence and identity"))
            reviews = self.approvals[cid]
            needed = set(REVIEW_ORDER[:3])
            if allowed is not None and allowed > 100000:
                needed.add("director")
            reviews_ok, rejected, returned, decision_ids = self._review_state(
                reviews, rev, trip_rev, needed)
            permit_ok = self._permit_ok(trip)
            ex = claim.get("finance_exception") or {}
            if not permit_ok:
                issues.append(issue(cid, "International trip lacks proven advance permission",
                                    "Finance", "Provide original permit decisions or version-scoped Finance exception"))
            cancelled = [x for x in self.cancellations.values()
                         if x["trip_id"] == claim.get("trip_id") and x["status"] == "confirmed"
                         and x["trip_revision"] == trip_rev]
            applicable_exception = bool(ex.get("officer") and str(ex.get("revision"))==str(rev))
            cancellation_exception = bool(applicable_exception and ex.get("cancellation_ref")
                                          and any(x["cancellation_id"] == ex["cancellation_ref"] for x in cancelled))
            if cancelled and not cancellation_exception:
                issues.append(issue(cid, "Confirmed cancellation affects claimed trip/permit",
                                    "Finance", "Resolve retained, refunded or recoverable cost against cancellation"))
            req = "REQ-" + cid
            matching = [e for e in self.finance
                        if e.get("claim_id") in (None, cid)
                        and e.get("request_id") in (req, req+"-v"+str(rev))]
            net = 0
            for event in matching:
                if event["event_type"] not in ("settled", "refund"):
                    continue
                amount = event.get("amount_cents")
                if isinstance(amount, int) and amount >= 0:
                    net += amount if event["event_type"] == "settled" else -amount
                    admitted_finance_ids.append(event["event_id"])
                else:
                    issues.append(issue(event["event_id"], "Finance settlement has invalid amount",
                                        "Finance", "Verify actual transfer/refund amount"))
            latest_finance = [x["event_type"] for x in matching]
            resolved = any(x["event_type"] == "resolution" for x in matching)
            accepted = any(x["event_type"] == "accepted" for x in matching)
            settled = any(x["event_type"] == "settled" for x in matching)
            has_finance_conflict = net < 0 or (net > 0 and allowed is not None and net != allowed)
            if has_finance_conflict:
                issues.append(issue(cid, "Finance net settlement is not equal to current entitlement",
                                    "Finance", "Reconcile partial payment, adjustment, refund or overpayment"))
            if claim.get("submission_status") == "withdrawn":
                status = "withdrawn"
            elif rejected:
                status = "rejected"
            elif (allowed is None or not permit_ok or
                  (cancelled and not cancellation_exception) or
                  (cancelled and cancellation_exception and not
                   (resolved or (settled and net == allowed and not has_finance_conflict)))):
                status = "held"
            elif returned:
                status = "held"
            elif not reviews_ok:
                status = "pending"
            elif "cancelled" in latest_finance and not settled:
                status = "held"
            elif net == allowed and settled and not has_finance_conflict:
                status = "closed-reimbursed"
            elif has_finance_conflict:
                status = "held"
            else:
                status = "ready"
            if net > 0 and not reviews_ok:
                issues.append(issue(cid, "Observed payment lacks current version approvals",
                                    "Finance", "Investigate payment or secure revised review"))
            if cancelled and not cancellation_exception and net > 0:
                issues.append(issue(cid, "Confirmed cancelled trip has observed paid reimbursement",
                                    "Finance", "Determine recovery/refund; do not reverse automatically"))
            claims.append({
                "claim_id": cid, "revision": rev,
                "trip_id": claim.get("trip_id") or "unmatched", "trip_revision": trip_rev,
                "status": status, "lines": lines,
                "allowed_cents": allowed, "paid_cents": max(0,net),
                "balance_cents": allowed-net if allowed is not None else None,
                "decision_ids": decision_ids,
                "next_owner": ("Finance" if status in ("held", "ready") and (net or not permit_ok or cancelled)
                               else "Travel Administration" if status in ("held", "pending") else None),
                "reason": ("Confirmed source reconciliation only; approvals and Finance events are separate from requests"
                           + ("; reviewer returned: " + ", ".join(returned) if returned else "")
                           + ("; reviewer rejected: " + ", ".join(rejected) if rejected else ""))
            })
            if reviews_ok and allowed is not None and status not in ("rejected", "withdrawn"):
                if status == "closed-reimbursed":
                    req_status = "settled"
                elif "cancelled" in latest_finance and not settled:
                    req_status = "cancelled"
                elif status == "held":
                    req_status = "held"
                elif accepted:
                    req_status = "accepted"
                else:
                    req_status = "proposed"
                requests.append({
                    "request_id": req, "claim_id": cid, "revision": rev,
                    "amount_cents": allowed, "payee": claim.get("employee_id") or "UNVERIFIED",
                    "currency": "EUR", "status": req_status, "decision_ids": decision_ids
                })
        cancellations = []
        for item in self.cancellations.values():
            x = dict(item)
            x["affected_claim_ids"] = sorted(
                c["claim_id"] for c in claims if c["trip_id"] == x["trip_id"])
            x["original_request_ids"] = sorted({
                e.get("request_id") for e in self.finance
                if e.get("claim_id") in x["affected_claim_ids"] and e.get("request_id")
            } | {
                req["request_id"] for req in requests if req["claim_id"] in x["affected_claim_ids"]
            })
            if x["status"] == "confirmed" and not x["affected_claim_ids"] and not x["original_request_ids"]:
                x["financial_status"] = "no-financial-effect"
            elif x["status"] == "confirmed":
                linked = [c for c in claims if c["claim_id"] in x["affected_claim_ids"]]
                if linked and all(c["status"] == "closed-reimbursed" for c in linked):
                    x["financial_status"] = "resolved"
                else:
                    x["financial_status"] = "unresolved"
            cancellations.append(x)
        return {"claims": claims, "requests": requests, "travel_cancellations": cancellations,
                "admitted_event_ids": sorted(set(x["event_id"] for x in self.finance)), "issues": issues}
