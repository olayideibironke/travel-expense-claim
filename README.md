# Travel Expense Claim — Challenge D

This repository contains a deterministic, evidence-preserving processor for Alderbridge Consulting travel reimbursement claims under POL-2026.2.

## Run

```bash
python3 src/process_claims.py
pytest -q
```

The processor emits four chronological sealed snapshots in `outputs/`, a `source-manifest.json`, and the required operational reports. It accepts optional normalized JSON source payloads in `inputs/`. With no payloads, it emits empty claim/request/cancellation state and explicit issues for each unavailable business source. This is intentional. The connected Drive metadata was discoverable, but the source payloads could not be downloaded in this environment.

## Evidence and decisions

The workflow requires itemized receipt evidence and settled merchant-payment evidence, applies Finance payment-date FX rates, applies destination lodging and meal caps to whole expense lines, preserves revisions, separates travel cancellations from Finance events, and does not invent approvals, payments, rates, caps, receipt values, or policy exceptions. The local policy PDF and original stakeholder interview remain unchanged under `source-inputs/` and `interviews/`.

## Outputs

- `outputs/claim-register.csv` — admitted claim rows, empty when claims are unavailable.
- `outputs/exception-report.json` — unresolved evidence and source limitations.
- `outputs/audit-evidence.json` — provenance and checks performed.
- `outputs/review-decisions.json` — admitted review decisions, empty when review ledger is unavailable.
- `outputs/source-manifest.json` — source availability, hashes, and snapshot hashes.
- `outputs/01-...json` through `outputs/04-...json` — schema-valid sealed snapshots linked by predecessor SHA-256.

The interview export is retained verbatim as required by the assignment. The repository's Entire integration is enabled. No commit, push, or Classroom submission is performed by this workflow.
