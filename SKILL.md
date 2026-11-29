# Alderbridge travel claim processing skill

Run `python3 src/process_claims.py` from the repository root. The command is deterministic and emits four chronological snapshots under `outputs/`. It accepts optional normalized JSON files under `inputs/`, while preserving unavailable source payloads as explicit issues.

The workflow applies the evidence rules captured by POL-2026.2 and the stakeholder interview. It requires an itemized receipt and settled merchant payment for each cost, uses Finance payment-date FX, applies destination lodging and meal caps to the whole line, and retains historical revisions. It never infers missing evidence, rates, caps, approvals, payments, or cancellations.

Validate with `pytest -q`. The snapshots conform to `snapshot.schema.json`, and each snapshot records the SHA-256 hash of its predecessor. Entire remains enabled and must be allowed to capture the eventual user-created commit.
