---
name: travel-expense-claim
description: Evidence-backed, versioned travel reimbursement claims from trip permission and paid costs through approvals, Finance reconciliation, later revisions and independent trip/permit cancellations.
---

# Travel Expense Claim — Alderbridge Consulting

The original stakeholder interview in `interviews/` and supplied
`snapshot.schema.json` must never be modified or reconstructed. Use only
actual authorized source binders, workbook tabs, Finance activity and policy.
This skill prepares human review and reconciliation drafts; it **does not**
approve travel, initiate payment, contact employees, change production travel
records or declare a claim closed without observed Finance settlement.

## 1. Source acquisition and provenance

Gather the original Initial Claims binder, Claim Updates binder, Receipts
binder and **all ten** tabs of Travel Registers. The four original Google
Drive IDs are listed in `README.md`. The current policy PDF is under
`source-inputs/`. Use approved access and retain exact source IDs, pages,
workbook/tab/row locators, versions and source hashes.

Do not treat Drive file metadata as downloaded content; don't infer a
missing receipt, merchant transaction, cap table, FX entry, sign-off or Finance
event. Keep private employee receipts and payment evidence out of the public
GitHub repo (`inputs/` is ignored by git).

When sources cannot be accessed, record an explicit evidence repair item.
The normalized JSON input adapter is a secondary representation requiring
references to original permitted evidence, not a substitute source.

## 2. Replay four source batches

Execute:

```bash
python -m pip install -r requirements.txt
python -m src.process_claims
python -m src.process_claims --validate
```

Optional unit validation:

```bash
python -m unittest discover -s tests -v
```

The runner creates four cumulative snapshots, each using
`travel-claim-snapshot/2` and a SHA-256 predecessor binding:
initial claims, claim updates, receipts, then registers. Earlier versions,
cost IDs, approval references, cancellation and Finance evidence are retained
across batches.

## 3. Admission and expense calculation

- Match employee ID, trip ID, cost ID, receipt currency and gross amount
  exactly across the itemized receipt and **settled** merchant transaction.
- Preserve the cost's **first** submission date across later claim revisions.
  Check two calendar months against the authorized end-of-trip date.
- Distinguish domestic travel from international travel authorization. Missing
  international prior permission is a Finance eligibility exception, not an
  automatically approved waiver.
- For lodging/meals compare the **whole line** against the destination cap
  multiplied by eligible nights/days; use the lesser amount.
- For non-EUR costs apply Finance's **payment-date** rate to each supported
  line with decimal arithmetic. Never invent missing FX/cap/category data.
- Mark unresolved lines and requests as held pending evidence and human action,
  not reimbursable or explicitly rejected without proof.

## 4. Approvals and Finance obligations

Budget owner precedes supervisor, with director review when the reviewed
claim entitlement exceeds EUR 1,000, subject to the actual policy and review
records. Review records must match the claim **and** trip revision. Material
changes re-open dependent review gates; old approvals must not be recycled.

A request remains **proposed** until evidence of human acceptance and dispatch
is independently supplied. Reconcile actual Finance events: pending, failed,
settled, refunded, partial, later corrections and prior-version obligations.
Never equate a request with a payment or mark a claim closed without matched
current approvals, exact entitlement and confirmed net settlement.

## 5. Travel/permit cancellations

Treat each valid cancellation_id as a process independent of claims and Finance.
Request and confirm events require their own IDs and target trip/permit
revisions. Reject orphan confirmations; do not merge travel cancellation IDs
into `admitted_event_ids`, reserved for Finance settlement events.

Confirmation does not automatically cancel a payment request or reverse a
settled reimbursement. Finance must separately reconcile the obligation and
record any actual refund, recovery or no-financial-effect conclusion.

## 6. Review outputs and failure policy

Use `outputs/claim-register.csv`, `exception-report.json`,
`audit-evidence.json`, `review-decisions.json` and the four linked snapshots.
Recheck all hashes after writing. Preserve unresolved records and the next
responsible owner; distinguish planned follow-up from observed completion.

A passing test suite is **not** evidence that the original binders were
retrieved. Synthetic tests live in isolated temporary directories and must
not populate the actual deliverables. Do not resubmit until the learner
reviews source completeness and current output limitations.
