# FreightIQ Sprint 3 Final Report

## Executive summary

Sprint 3 is complete for bounded synthetic development optimization, but
formal operational acceptance remains blocked. The repository implements
deterministic complete-plan selection, tide/transfer evaluation, frozen
forecast integration, bounded stochastic selection and versioned explainability
serialization.

## Verified state

- 160 tests passed after the dataset extension (153 original and seven new).
- Phase 11 target suite includes new stochastic explainability coverage.
- Database-backed Capesize verification PASS against the already-running verified container (read-only).
- 21,912 freight observations.
- 12 supported forecasting scenario combinations.
- Frozen model checksum verified.
- Synthetic S1-S10: 9 PASS, 0 FAIL, 1 BLOCKED.

## Genuine baseline evidence

The final baseline demo executes B0, B1 and the actual deterministic SCIP
solver against identical synthetic obligations. Actual output is:

- B0: USD 1,030,400
- B1: USD 1,030,400
- FreightIQ: USD 920,540
- Absolute savings: USD 109,860
- Percentage savings: 10.6619%

This is synthetic evidence only. The older manually supplied USD 980,000 and
4.8913% result is not used as verified optimizer performance.

## Known limitations

- S2 blocked by missing Dhamra data and unsupported forecast mapping.
- Database community index rows remain absent.
- Formal S1-S10 operational acceptance is not run.
- Multi-cargo global MILP and full route generation are not implemented.
- Replay is only synthetic historical forecast generation, not a complete realized-market replay.

## Readiness

- Software development: PASS
- Deterministic correctness: PASS for bounded candidates
- Stochastic correctness: PASS for bounded candidates
- Synthetic acceptance: 9 PASS / 1 BLOCKED
- Verified baseline: synthetic PASS
- Formal Sprint 3 acceptance: BLOCKED
- Database persistence: disposable staging PASS; verified deployment blocked pending approval
- Sprint 4: not implemented in this extension
- Operational deployment: BLOCKED

## Dataset extension

Research processing and development-only loader checks **PASS**. The vessel
snapshot yielded 11,727 screened rows and 174 quarantined dry-bulk rows, with
zero operational candidates. The demurrage snapshot yielded 2,500 screened
rows and 1,823 implied rate observations, with zero verified contractual rates.
Neither snapshot contains lighterage tariffs. S2 remains blocked and formal
operational acceptance was not run. See the [integration report](DATASET_INTEGRATION_REPORT.md)
and [post-dataset regression](POST_DATASET_REGRESSION_REPORT.md) for evidence.

## Final closure supplement

The [closure decision](SPRINT3_CLOSURE_REPORT.md) supersedes earlier readiness
counts: 167 tests pass, but 9 fixture passes are not 9 full formal acceptances.
S2 remains blocked; no formal operational case was executed. Public tariff and
design references are research context. Disposable DDL and index ingestion passed;
neither was applied to the verified database.
