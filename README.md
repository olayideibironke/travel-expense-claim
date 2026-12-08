# Challenge D — Travel Expense Claim

**Source-backed synthetic training case recovered and processed.**
This project is the original Challenge D repository for the Just Ventures AI
Fellowship's Alderbridge Consulting travel reimbursement exercise. The supplied
`snapshot.schema.json`, original Work Sim interview export, and local training
policy PDF are **unchanged**.

The previous submission scored **20/100** and contained empty registers because
the original case sources had not been retrieved. The connected Google Drive
source PDFs and all **ten** tabs of the Travel Registers workbook have now been
read directly; source-located normalized extracts are committed under
`case-data/`, and four sequential evidence-backed outputs are generated under
`outputs/`.

## Original evidence recovered

| Original source | Drive file ID | Extracted training-case rows |
| --- | --- | ---: |
| Initial Claims PDF (120 pages) | `13sRj6s_kMeP1hsYGstWWmfkb6SCN1YOS` | 120 claim revisions |
| Claim Updates PDF (7 pages) | `16829RwrGrMCK9oq5TnWuytFewGk_8xQP` | 7 claim revisions |
| Receipts PDF (102 pages) | `1Ynn1VLH-faRIy91xy95rOWwCBhy5mjjM` | 203 receipts |
| Travel Registers (10 tabs) | `1338nvKD6rgAdLgGRhYCMMlQyDNLK0sE8pvFWrZAaaxg` | 864 normalized activity records |

All source files explicitly identify the contents as **synthetic business
exercise records**. This repository does **not** contain any real employee's
reimbursement information or actual banking credentials.

Each normalized event retains an exact Drive source ID, a page number or
`'Tab'!row N` locator and a recorded arrival batch. Original Google Drive PDF
SHA-256 checksums and the source Sheet's last-modified timestamp are stored in
the generated source manifest. The extracts are secondary representations;
read the actual PDFs/workbook for the underlying evidence. Do **not** modify
these originals, and do not confuse generated records with live financial
transactions.

## Four-stage chronological workflow

1. Initial claim/receipt/trip evidence, policies, initial reviews and Finance
   acceptance recorded as arrival batch 1.
2. Finance settlements, failures, refunds and business cancellations admitted
   from arrival batch 2, without changing original claim evidence.
3. New/updated claim versions, review decisions, Finance exceptions, recovery
   entries and changes from arrival batch 3.
4. Final revision, Finance activity and cancellation replay from batch 4.

Each stage captures a schema-validated JSON snapshot with a same-run ID,
a SHA-256 predecessor pointer and cumulative source-event provenance.
A repeated activity ID is recognized as a replay and never double-counted.

## Reimbursement decision rules

The Python 3.12 processor in `src/ledger.py` implements these guarded rules:

- Match exact claim, trip, employee, cost and receipt IDs, plus currency and
  gross amount, against **both** an itemized receipt and independently settled
  merchant payment.
- Treat trip/permit revisions and claim revisions separately. Human review
  decisions bind to the claim and trip version, with returned/rejected reviews
  blocking escalation.
- International trips require source-backed permit approvals before their
  first committed travel payment; unsupported travel is held.
- Preserve original first-submission dates across revisions; enforce the
  two-calendar-month policy deadline unless the **supplied** Finance exception
  explicitly covers late filing.
- Apply effective destination caps for lodging/meals to the whole claimed
  line, based on documented nights/days. Use the Finance FX rate for the
  original merchant payment date and decimal half-up arithmetic.
- Require applicable administration, budget-owner, supervisor and
  higher-value director gates, without inferring approvals.
- Distinguish proposed or accepted Finance requests from actual settlement,
  refund, failed payment, authorization to retry, cancellation and resolution.
- Prevent double reimbursement when a later claim explicitly links to a
  previously paid claim (for example, C24 referencing C03).
- Track travel/permit cancellation requests and confirmations independently
  of payments and reimbursement reversals. No refund is invented.

These are strict evidence reconciliation rules, not a live expense system.

## Run and verify

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.process_claims
python -m src.process_claims --validate
```

The default input is the source-located, derived training-case data in
`case-data/`. Use `--inputs PATH` for an isolated alternate source export.
Local `inputs/` and private source material are ignored by Git. GitHub Actions
runs the unit and original-case regression tests, regenerates the outputs,
validates the original unchanged schema, and commits refreshed outputs on
successful pushes to `main`.

## Outputs for assessor review

| File | Contents |
| --- | --- |
| `outputs/01-batch-01-initial-claims.json` | Initial cumulative arrival snapshot |
| `outputs/02-batch-02-finance-and-cancellations.json` | Admitted Finance events and cancellation changes |
| `outputs/03-batch-03-claim-revisions.json` | Updated claims, evidence, reviews and Finance exceptions |
| `outputs/04-batch-04-final-resolutions.json` | Final cumulative claim/request/cancellation state |
| `outputs/claim-register.csv` | Claim-by-claim current decision status and EUR cents |
| `outputs/review-decisions.json` | Actual *training-case* human decisions, not inferred approvals |
| `outputs/exception-report.json` | Reasons, responsible owners and unresolved source issues |
| `outputs/audit-evidence.json` | Source IDs, locators and validation checks |
| `outputs/source-manifest.json` | Original evidence identity, extract hashes and snapshot chain |

The final dataset includes **121 distinct claim IDs**, including the linked
additional claim C24; the four snapshots replay the provided training case
rather than fictional replacement transactions. Case-specific regression
tests cover the late exception on C12, corrected EUR 80 retained balance on
C19, the EUR 20 non-refundable residual on C121, and business cancellation
separation.

### Important limitations and review boundaries

All outcomes are **exercise evaluations** only. There is no actual expense
payment, approval, accounting write-back or employee notification. The
repository's CI success validates the implemented rules and source links;
it does not guarantee a higher Tacitt score or imply assessor acceptance.
Unresolved statuses are intentionally visible and must not be claimed paid.

Do not modify `interviews/project-d-travel-expense-claim-20261125-2207.md`
or `snapshot.schema.json`. Use complete-file replacements for code changes.
Recheck the latest GitHub Actions run and assessor-facing outputs before
unsubmitting/resubmitting the same repository link.


## Tacitt assessment follow-up — isolated, unsubmitted attempt preparation

The **existing graded Attempt 2 of 2** remains at **73.3/100**, while Tacitt's
passing score is 80. The facilitator has not yet confirmed whether a further
assessment attempt is available. **Do not unsubmit Classroom or replace the
graded main branch.** This `challenge-d-attempt3-prep` branch is an independent,
reviewable preparation only.

Tacitt's published handoff contract requires a Skill entrypoint at
`skills/travel-expense-claim/SKILL.md` and a run-specific artifact directory.
That structure is prepared by the following commands, without rewriting the
submitted main branch:

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.process_claims
python -m src.process_claims --validate
python -m src.assessment_handoff --run-id challenge-d-attempt3-prep
```

Run the same final command twice to verify byte-for-byte idempotence.
For newly changed inputs, choose a **new run ID**; never replace a sealed
batch. The preparation outputs live at:

```text
skills/travel-expense-claim/SKILL.md
artifacts/runs/challenge-d-attempt3-prep/sources.json
artifacts/runs/challenge-d-attempt3-prep/batches/batch-01-initial-claims.json
artifacts/runs/challenge-d-attempt3-prep/batches/batch-02-finance-and-cancellations.json
artifacts/runs/challenge-d-attempt3-prep/batches/batch-03-claim-revisions.json
artifacts/runs/challenge-d-attempt3-prep/batches/batch-04-final-resolutions.json
artifacts/runs/challenge-d-attempt3-prep/claims.csv
artifacts/runs/challenge-d-attempt3-prep/report.md
artifacts/runs/challenge-d-attempt3-prep/tasks.json
```

### Continuation, missing evidence and failure semantics

The existing `src.process_claims` replays source-located original exercise
events in four documented arrival stages. Each stage is schema-validated and
carries a SHA-256 predecessor reference. Status categories are:

- **Supported:** source files were read and every required artifact validates;
  individual claims can still need human work.
- **Partial:** the source batch was consumed but some claims remain held or
  pending and separately owned repair tasks are identified.
- **Blocked:** a source could not be consumed, so no new successful batch
  state should be claimed; preserve the last seal and record the failure.
- **Deferred:** the claim is waiting on a permitted human decision rather
  than having an engine execution failure.

The preparation handoff organizes missing evidence at **cost-item level**,
not just claim level. For example, a source FX rate can arrive while a
different cost's receipt is still absent: only the FX-related task resolves.
The task queue is internal, stable across replay, and **does not send
notifications, grant approvals or instruct Finance to pay**. It publishes
opened, retained and resolved task views at every batch.

The resulting run-scoped `sources.json` reports hashes and source status,
`claims.csv` uses the assessor's required current-register columns,
and `report.md` reconciles known allowed, net settled and balances in
EUR cents, including unknown-vs-zero and the repair queue.

The original materials remain immutable: do not edit
`interviews/project-d-travel-expense-claim-20261125-2207.md`,
`snapshot.schema.json` or the policy source PDF. Any future Tacitt
private comment must refer to authentic existing Entire.io capture
checkpoints—not a reconstructed capture record.
