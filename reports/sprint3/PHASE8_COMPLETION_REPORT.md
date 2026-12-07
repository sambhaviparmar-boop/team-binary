# Phase 8 Completion Report

## Scenario readiness

- PASS: 9 synthetic scenarios (S1, S3, S4, S5, S6, S7, S8, S9, S10)
- FAIL: 0
- BLOCKED: 1 (S2)
- NOT RUN: 0 synthetic executions
- Formal operational acceptance: NOT RUN for all S1-S10

The 9 PASS results demonstrate bounded synthetic software behavior only.
They do not establish real maritime feasibility or commercial savings.

## Community-derived market-index gap

The packaged CSV contains 771 valid records: 257 each for BDI, BCI and BPI.
There are no duplicate index/date rows and no invalid or non-positive values.
The verified database currently contains zero corresponding
community-derived market-observation rows.

Docker daemon access was unavailable, so disposable TimescaleDB ingestion
testing could not be executed. No verified database write was performed.

The exact proposed ingestion command and source classification are documented
in [OPERATIONAL_DATA_VERIFICATION_REGISTER.md](../../docs/sprint3/OPERATIONAL_DATA_VERIFICATION_REGISTER.md).

## Readiness for Phase 9

Phase 9 synthetic baseline/replay work may proceed only in clearly labelled
synthetic mode. Formal Sprint 3 acceptance, operational deployment and
real-world market replay remain blocked.

## Final regression evidence

- 140 Sprint 3 tests passed.
- Four optimization/demo commands passed.
- Acceptance runner passed.
- Python compilation passed.
- Frozen model SHA-256 remains unchanged.
- `.venv/bin/python -m FreightForcasting.verify_capesize` failed on final
  execution because the verified database was unavailable, not because of a
  model checksum or CSV/model assertion.
- The Docker daemon was unavailable for disposable TimescaleDB ingestion.
