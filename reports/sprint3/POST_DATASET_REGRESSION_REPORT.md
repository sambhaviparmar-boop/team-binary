# Post-dataset Sprint 3 regression

**PASS — 160 tests** (153 original and seven new); no original test removed.
The three warnings are OR-Tools/SWIG deprecations. Runtime: Python 3.13.17,
OR-Tools 9.15.6755, SCIP 10.0.0. Each command was run separately; see the
[exit-status log](regression_logs/status.txt) and linked output below.

| Check | Status / exit | Output |
|---|---|---|
| `.venv/bin/python -m pip check` | PASS / 0 | [log](regression_logs/pip_check.log) |
| `.venv/bin/python -m pytest -v tests/sprint3` | PASS / 0 | [log](regression_logs/pytest.log) |
| `.venv/bin/python -m FreightForcasting.verify_capesize` | PASS / 0 | [log](regression_logs/capesize.log) |
| `validation.sprint3.deterministic_demo` | PASS / 0 | [log](regression_logs/deterministic_demo.log) |
| `validation.sprint3.transfer_optimization_demo` | PASS / 0 | [log](regression_logs/transfer_optimization_demo.log) |
| `validation.sprint3.forecast_optimization_demo` | PASS / 0 | [log](regression_logs/forecast_optimization_demo.log) |
| `validation.sprint3.stochastic_optimization_demo` | PASS / 0 | [log](regression_logs/stochastic_optimization_demo.log) |
| `validation.sprint3.run_acceptance_scenarios` | PASS / 0; S2 BLOCKED | [log](regression_logs/run_acceptance_scenarios.log) |
| `validation.sprint3.baseline_comparison_demo` | PASS / 0 | [log](regression_logs/baseline_comparison_demo.log) |
| `validation.sprint3.explainable_optimization_demo` | PASS / 0 | [log](regression_logs/explainable_optimization_demo.log) |
| `validation.sprint3.market_replay` | PASS / 0, synthetic only | [log](regression_logs/market_replay.log) |
| `validation.sprint3.sensitivity_analysis` | PASS / 0 | [log](regression_logs/sensitivity_analysis.log) |
| Vessel processor | PASS / 0 | [log](regression_logs/vessel_processing.log) |
| Demurrage processor | PASS / 0 | [log](regression_logs/demurrage_processing.log) |
| Combined dataset validator | PASS / 0 | [log](regression_logs/dataset_validation.log) |
| `validation.sprint3.vessel_dataset_demo` | PASS / 0 | [log](regression_logs/vessel_demo.log) |
| `validation.sprint3.demurrage_dataset_demo --demurrage-id DEM-0000000002` | PASS / 0 | [log](regression_logs/demurrage_demo.log) |
| Python compilation (optimization, validation, Sprint 3 tests and data scripts) | PASS / 0 | [log](regression_logs/compilation.log) |
| Docker availability and disposable TimescaleDB staging | PASS / 0 | [log](regression_logs/disposable_staging.log) |
| Git working-tree verification | PASS / 0 outside the sandbox | [log](regression_logs/git.log) |
| Read-only model, database, raw-file and protected-file integrity | PASS / 0 | [log](regression_logs/read_only_integrity.log) |
| Verified database migration 004 and research staging | NOT RUN; no authorization to write | Verified DB read-only checks below |
| Formal operational S1–S10 acceptance | NOT RUN; operational inputs missing | [Case evidence](scenario_acceptance.json) |

The short module names in the table were each executed with `.venv/bin/python -m`.

## Frozen assets and verified database

The Capesize model SHA-256 is
`8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`; the calibration
metadata references that exact hash. The verified container was already running.
A forced read-only connection returned 21,912 freight observations; neither
`vessel_specs`, `cost_parameters`, nor the research schema was present. The
Capesize verifier confirmed eight validated foreign keys, one successful
Capesize import, 24 expanded historical predictions and 480 legacy predictions.
No verified-container restart, migration, write or volume operation was needed.

Git CLI initially failed inside the sandbox with a macOS developer-tools error,
but the approved outside-sandbox check passed. The five tracked notebooks and
`requirements.txt` matched their Git index blob hashes byte-for-byte and have no diff against HEAD. The
branch reference in `.git/HEAD` is `feature/sprint3-optimization`. The two raw
snapshots still match the initially observed hashes in the [manifest](source_manifest.json).

## Corrected handover defects

- The [stochastic response](stochastic_recommendation.json) now uses the flat response contract. Probability-weighted components reconcile: USD 900,000 freight + USD 500 port charges + USD 40 handling = USD 900,540 expected cost. The total line is a subtotal, not an additional charge.
- B1 keeps its direct-first rule and can take an explicitly supplied, feasibly evaluated, fully costed lighterage plan if no direct vessel qualifies. The regression also verifies that it does not report savings from an absent transfer.
- The baseline demo exits nonzero before publishing on oracle disagreement. Its successful existing synthetic case still reports B0 = B1 = USD 1,030,400, FreightIQ = USD 920,540, and 10.6619% illustrative savings, without changing the input assumptions.
- The root README now links the Sprint 3 runbook, demo guide, blockers and dataset workflow.

## Acceptance assessment

S1 and S3–S10 **PASS** for synthetic evidence; S2 **BLOCKED** for Dhamra berth,
route, transfer, cost and supported forecast inputs. No lighterage tariffs
were received. The verified database remains untouched. This extension passes
for bounded development use, not for operational deployment.
