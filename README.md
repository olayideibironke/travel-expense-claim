# Challenge D — Alderbridge Travel Expense Claim

**Status: code enhanced and tested; original source records still required.**
This repository remains the user's original Challenge D fork. The complete
Work Sim interview and supplied `snapshot.schema.json` remain unchanged.

## What this revision actually does

The original November submission produced empty claim and decision registers,
because the source binders and ten-tab Travel Registers workbook could not be
downloaded. The improved Python 3.12 engine now supports:

- Four consecutive, SHA-256-linked source snapshots that retain prior claim,
  request, cancellation and Finance state.
- Case-sensitive trip, claim, revision, employee and cost identifiers.
- Distinct trip revisions and claim revisions; approvals must cite both.
- Itemized receipt **AND** matching independently settled merchant payment.
- Two-calendar-month cost filing deadline based on earliest submission.
- Whole-line lodging/meal caps by destination and eligible night/day count;
  no invented rates or caps for unknown destinations.
- Decimal conversion using the exact Finance payment-date EUR rate, with
  half-up rounding only after line-level conversion.
- Version-scoped budget-owner, supervisor and higher-value director reviews.
- Reconciliation of actual Finance settlement/refund events; no closure from
  a proposed payment request alone. Older-version Finance events stay visible
  as exceptions when claims are revised.
- Trip and permit cancellation requests/confirmations **separate** from
  payment reversals and Finance events. Orphan confirmations are rejected.

**Important:** This is a source-backed *engine*, not an assertion that claims
were processed. The source files below are still missing from its authorized
input directory, so published operational outputs contain no fictitious
employees, transactions, approvals or payments.

## Runtime and one end-to-end command

Python **3.12**; dependencies are in `requirements.txt`. From repo root:

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.process_claims
python -m src.process_claims --validate
```

The normal run regenerates the four stage files and final review package under
`outputs/`. Validation uses the original unchanged `snapshot.schema.json`,
checks predecessor hashes and verifies the source manifest.

GitHub Actions runs these commands automatically. Synthetic unit tests use
isolated temporary directories; no fictional test records enter `outputs/`.

## Original case sources requiring connection

The previous submission identified the following real Google Drive file IDs.
A file ID is **metadata**, not the underlying PDF or spreadsheet evidence.

| Source | Google Drive ID |
| --- | --- |
| Initial Claims PDF | `13sRj6s_kMeP1hsYGstWWmfkb6SCN1YOS` |
| Claim Updates PDF | `16829RwrGrMCK9oq5TnWuytFewGk_8xQP` |
| Receipts PDF | `1Ynn1VLH-faRIy91xy95rOWwCBhy5mjjM` |
| Travel Registers (ten tabs) | `1338nvKD6rgAdLgGRhYCMMlQyDNLK0sE8pvFWrZAaaxg` |

**Human assistance needed:** Connect Google Drive when offered, or upload the
four original files if you have authorized copies. Please do not paste private
employee financial or payment identifiers into public chat or GitHub. The
machine cannot replace unavailable business records with mock source data.

## Normalized input adapter (secondary evidence only)

The local `inputs/` directory is intentionally in `.gitignore`. For actual
retrieved records, a source-preserving adapter can produce these four files:

- `inputs/initial-claims.json`
- `inputs/claim-updates.json`
- `inputs/receipts.json`
- `inputs/registers.json`

Each contains a JSON object with `source_id` matching the filename stem and
`events` array. **Every event must have `event_id`, `type`, `source_ref` and
`locator`**, where `source_ref` identifies the original Drive binder or
workbook and `locator` identifies the actual page, tab, row or document section.
These values must come from the source; don't invent them.

Supported normalized event types are:

`trip`, `claim`, `receipt`, `merchant`, `cap`, `fx`,
`review`, `finance`, `cancellation`.

Examples of *field names*, not illustrative real data: `trip_id`,
`revision`, `employee_id`, `ended_at`, `destination`, `cost_id`,
`category`, `gross_cents`, `currency`, `paid_at`, `units`,
`itemized`, `status`, `cap_cents`, `eur_per_unit`,
`trip_revision`, `role`, `decision`, `request_id`,
`amount_cents`, `cancellation_id`, `action`, `timestamp`.
Each JSON row must cite the relevant original source, and a later correction
must retain the old revision and first submission date.

Source PDFs remain authoritative, and a normalized JSON export is *not*
permission to bypass the underlying record. There is no automated upload,
approval, payment instruction, invitation, or production system change.

## Published outputs

- `outputs/01-...json` to `outputs/04-...json`: cumulative, chained snapshots.
- `outputs/source-manifest.json`: input/source availability and hashes.
- `outputs/claim-register.csv`: claims supported by actual records; blank
  when no real claims are supplied.
- `outputs/exception-report.json`: explicit source and evidence repair queue.
- `outputs/audit-evidence.json`: source identity and checks.
- `outputs/review-decisions.json`: supplied human decisions only.

The preserved `source-inputs/Alderbridge_Travel_Reimbursement_Policy.pdf`
is the local training-case policy. `interviews/` holds the untouched
stakeholder export. `SKILL.md` describes the Agent Skill process.

**Review boundary:** A GitHub Actions green check verifies code and outputs,
not that original records or authorized human decisions were accessible.
The latest reported Tacitt score is **20/100**; no reassessment has been
performed or resubmitted in this revision.
