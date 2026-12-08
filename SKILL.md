---
name: travel-expense-claim
description: Reconcile the four chronological arrival batches of the original synthetic Alderbridge travel reimbursement exercise, with exact source locators, revision gates, Finance settlement and independent cancellations.
---

# Alderbridge Travel Expense Claim — Agent Skill

**Scope:** Analyze the authorized *synthetic training business case* from
the supplied PDF claims and receipts, ten-tab Travel Registers workbook,
original Work Sim stakeholder interview and policy PDF. Do not approve or
initiate actual travel, transfers, reimbursement, refunds, calendar events
or employee messages.

## 1. Source identity and invariants

The 120-page Initial Claims PDF, seven-page Claim Updates PDF, 102-page
Receipts PDF and all ten Travel Registers tabs were retrieved using the
user-connected Google Drive integration. Identifiers are in `README.md`.

Source-located **synthetic** normalized extracts are under `case-data/`:
`initial-claims.json`, `claim-updates.json`, `receipts.json`,
`registers.json`. Each original event carries `source_ref` (exact Drive
file ID), `locator` (PDF page or tab/row), `arrival_batch`, `event_id`
and `type`. Original PDF SHA-256 values are recorded in the manifest.
Sheet metadata is time-stamped; Sheets do not supply an original byte
checksum. Never substitute invented case events for missing source evidence.

The original interview in `interviews/` and starter
`snapshot.schema.json` are immutable. Do not place real employee or
bank-account records in this public repository; the extracted exercise uses
only synthetic employee/payee IDs.

## 2. Replay arrival batches, not source-file order

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.process_claims
python -m src.process_claims --validate
```

Arrival batch 1 includes initial claims, receipts, merchant data, first
reviews and accepted Finance requests. Stage 2 adds source-arrived Finance
settlements and cancellation confirmations. Stage 3 adds new/updated claim
revisions (including C24 and source-backed Finance exceptions). Stage 4
adds final claim/Finance/cancellation events. Never reclassify earlier
events as later just because a different PDF contains them.

Four SHA-256-linked snapshots must validate against the unchanged
`travel-claim-snapshot/2` contract. Keep stable event IDs and reject a
replayed event instead of duplicating payments or cancellation effects.

## 3. Match and calculate each expense

Use exact employee, trip, cost, receipt and merchant-transaction IDs.
Require both an itemized receipt and a matching **settled** merchant
payment with the correct gross amount, currency, trip and employee.
Preserve the original cost first-submission date across revisions.

Enforce the two-calendar-month filing deadline from trip end, with explicit
revision- and line-scoped Finance exceptions only when supplied by an
authorized Finance source. For lodging/meals, apply the effective destination
per-unit caps to whole lines based on supported nights or days. For
non-EUR lines, use the exact merchant payment-date Finance exchange rate.
Calculate in decimal minor units with half-up rounding. Personal expenses
are excluded; unknown categorization, absent cap and missing FX are held.

For a later claim such as C24 that explicitly references earlier C03,
retain the valid prior settlement and exclude the duplicated original cost
from the later claim. The additional genuinely new expense may remain
eligible. Do not issue a second payment for the same merchant cost.

## 4. Human review and Finance separation

Administration, budget owner, supervisor, director and permit decisions are
supplied in the original Review ledger and Review packets tabs. Scope them
to the exact subject, trip, permit and claim revision. A return or rejection
does not equal approval; changed facts invalidate stale approvals. High-value
EUR 1,000 thresholds and international permit gates must remain distinguishable.

Finance activity includes accepted, failed, retry_authorized, cancelled,
settled, adjustment, refund and resolution events. Record actual admitted
Finance IDs; never equate a proposed request with a completed transfer.
Check net settled-minus-refunded amounts against allowed entitlement.
Version-corrected Finance exceptions on C12, C19 and C121 are from the
original update PDF, not assistant-created approvals.

## 5. Travel and permit cancellations

The Travel cancellations tab has cancellation process IDs separate from
Finance request/event IDs. Confirmations must reference matching initiation
and trip/permit versions; confirm-after-request ordering is required even
inside the same arrival batch. A cancellation does not automatically
reverse an already paid amount. Reconcile any retained allowed amounts
and actual Finance refunds before marking financial resolution.

Examples from the supplied exercise are TC018, TC019, TC121 and TC122.
Where there is no affected claim/request and no financial evidence, report
no-financial-effect rather than inventing a payment.

## 6. Outputs and explicit exceptions

Review:
- `outputs/01-...` through `04-...`: cumulative snapshots
- `outputs/claim-register.csv`: current claim and Finance state
- `outputs/review-decisions.json`: actual reviewer records
- `outputs/exception-report.json`: unresolved issues with action owners
- `outputs/audit-evidence.json`: source locators and checks
- `outputs/source-manifest.json`: original IDs/hashes and snapshot chain

The green GitHub Actions check means the processing engine, snapshots,
schema and regression tests pass. It does **not** mean the reviewer has
awarded a new grade, that every claim was paid, or that any production
reimbursement was executed. Retain unsupported and disputed cases for
human review and resubmit only through the learner's own course workflow.
