# Challenge D — Alderbridge operations handoff

Run ID: \`challenge-d-attempt3-prep\` (preparatory branch; no new Tacitt attempt)

## Completed work and amounts

- 121 claim IDs evaluated against the original *synthetic exercise* records.
- 103 claims show a matched net Finance settlement and closure.
- Known allowed amount across claim states: **1351916 EUR cents**; this is not all payable.
- Net Finance paid amount across claim states: **1203415 EUR cents**.
- Known outstanding balances across claim states: **148501 EUR cents**; **6** claims have unknown balances (do not treat unknown as zero).
- 103 source-derived proposed/accepted/settled request records; a request is not automatically a payment.
- 4 travel or permit cancellation processes monitored independently.

### Status breakdown

| Status | Number |
|---|---:|
| closed-reimbursed | 103 |
| held | 9 |
| pending | 7 |
| rejected | 1 |
| withdrawn | 1 |

## Source and replay safeguards

- \`sources.json\` records every original source identifier, local hash, and read status.
- Four snapshots under \`batches/\` are chained and validated with the starter schema.
- A re-run with the same inputs and run ID is byte-for-byte idempotent;
  a changed output cannot overwrite a sealed batch without a *new* run ID.
- Real submissions, approvals, refunds and notifications were not executed.
- Case clock is unavailable in the current extracted manifest and is explicitly null, not today's date.

## Repair queue and partial updates

- **17** distinct, independently addressable proposed tasks remain open.
- Task IDs are stable by claim, cost and evidence type. They are proposals only, not sent emails.
- Supplying one cost's matching evidence can close that task while other cost tasks stay open.
- Do not assume a disappearance from the queue means Finance paid; examine the new snapshot.

| Batch | New tasks | Continuing tasks | Resolved tasks | Open after batch |
|---|---:|---:|---:|---:|
| batch-01-initial-claims | 18 | 0 | 0 | 18 |
| batch-02-finance-and-cancellations | 5 | 18 | 0 | 23 |
| batch-03-claim-revisions | 1 | 18 | 5 | 19 |
| batch-04-final-resolutions | 0 | 17 | 2 | 17 |

### Current work owners

| Task ID | Claim | Cost | Evidence needed | Owner | State |
|---|---|---|---|---|---|
| EVID-63d68867edf389c9 | C08 | COST-08 | Receipt and merchant settlement evidence | Employee / Finance | open |
| REVIEW-dee9ef0ea4f2b5de | C10 | — | Human review or Finance reconciliation | Finance | open |
| REVIEW-188a091ede8e0e94 | C112 | — | Human review or Finance reconciliation | Travel Administration | open |
| REVIEW-1acc5c73e6dd25c2 | C113 | — | Human review or Finance reconciliation | Travel Administration | open |
| EVID-ead51af719022da6 | C114 | COST-114-2 | Receipt and merchant settlement evidence | Employee / Finance | open |
| EVID-3348a2c34cdfe270 | C116 | COST-116-1 | Applicable destination cap | Finance | open |
| EVID-b7e99903d5384ff5 | C116 | COST-116-2 | Finance FX rate | Finance | open |
| EVID-060db79fa9fbee4a | C117 | COST-117-1 | Source evidence for cost eligibility | Travel Administration / Finance | open |
| REVIEW-6120319ebabb3047 | C118 | — | Human review or Finance reconciliation | Travel Administration | open |
| REVIEW-ee2bc0f9d10328e7 | C119 | — | Human review or Finance reconciliation | Travel Administration | open |
| REVIEW-8d206e59a96c40a4 | C15 | — | Human review or Finance reconciliation | Travel Administration | open |
| REVIEW-b7de8c5d928282cb | C18 | — | Human review or Finance reconciliation | Travel Administration | open |
| REVIEW-f5ecf42d39586e31 | C21 | — | Human review or Finance reconciliation | Travel Administration | open |
| EVID-f9692e1b4cba1490 | C22 | COST-22 | Finance FX rate | Finance | open |
| EVID-8cb9e0957165a526 | C23 | COST-23 | Applicable destination cap | Finance | open |
| REVIEW-a6cb2e8b5816885f | C25 | — | Human review or Finance reconciliation | Finance | open |
| REVIEW-303cab870d2043f3 | C26 | — | Human review or Finance reconciliation | Travel Administration | open |

## Limitations and human authority

- These records belong to the fictional training case only.
- Open tasks are not approval requests that were actually dispatched.
- Financial closure is based on observed Finance events, not an instruction to pay.
- Tacitt attempt 2 of 2 remains the graded submission; this branch is not submitted.
