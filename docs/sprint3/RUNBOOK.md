# FreightIQ Sprint 3 Runbook

## Environment

Supported: Python 3.13. Use the repository virtual environment.

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install -r requirements-sprint3.txt
.venv/bin/python -m pip check
```

## Offline tests

```bash
.venv/bin/python -m pytest -v tests/sprint3
.venv/bin/python -m compileall -q optimization validation/sprint3 tests/sprint3
```

## Demonstrations

```bash
.venv/bin/python -m validation.sprint3.run --mode all
.venv/bin/python -m validation.sprint3.run --mode replay --export-dir /tmp/freightiq-replay
.venv/bin/python -m validation.sprint3.run --help
```

The unified command does not overwrite repository reports or contract examples.
It emits JSON and optionally exports JSON and CSV for tabular checks. The
datasets mode expects the local screened vessel and demurrage data described in
the final report; use `--demurrage-id` to select a specific research record.
The published-forecast procurement demo remains a separate command because it
requires a verified publication and its dedicated read-only research connection.
Legacy commands still work and retain their original output locations:

```bash
.venv/bin/python -m validation.sprint3.deterministic_demo
.venv/bin/python -m validation.sprint3.transfer_optimization_demo
.venv/bin/python -m validation.sprint3.forecast_optimization_demo
.venv/bin/python -m validation.sprint3.stochastic_optimization_demo
.venv/bin/python -m validation.sprint3.run_acceptance_scenarios
.venv/bin/python -m validation.sprint3.baseline_comparison_demo
.venv/bin/python -m validation.sprint3.explainable_optimization_demo
.venv/bin/python -m validation.sprint3.market_replay
.venv/bin/python -m validation.sprint3.sensitivity_analysis
```

## Database

The existing isolated container is named `freightiq-verification-db` and
normally maps port 55433. Start it only for read-only verification:

```bash
docker start freightiq-verification-db
.venv/bin/python -m FreightForcasting.verify_capesize
```

Do not apply migration 004 or load community market-index rows into the
verified database without explicit approval.

### Store and recover non-operational validation evidence

Use the normal Compose database (host port 5433), not the isolated
verification instance. Apply the additive
[evidence migration](../../Data%20Collection/04_Database/sql/005_sprint3_validation_evidence.sql)
to an existing volume once; it is safe to reapply. Set
`SPRINT3_EVIDENCE_DATABASE_URL` to the Compose database connection string
using your local credential setup. Then run:

```bash
docker compose --env-file .env -f 'Data Collection/04_Database/docker-compose.yml' \
  exec -T timescaledb psql -X -v ON_ERROR_STOP=1 -U freightiq -d freightiq \
  < 'Data Collection/04_Database/sql/005_sprint3_validation_evidence.sql'

.venv/bin/python -m validation.sprint3.run --mode all --persist
.venv/bin/python -m validation.sprint3.run --archive-existing reports/sprint3
.venv/bin/python -m validation.sprint3.run --retrieve "$EVIDENCE_ID" --export-dir /tmp/freightiq-evidence
```

The archive command imports only known Sprint 3 generated JSON/CSV reports.
Persistence prints the evidence ID to stderr and leaves JSON on stdout.
IDs are content digests: retrying the same payload does not duplicate rows.
Retrieve by ID to reproduce the exact archived export bytes. History is
queryable by mode and recording time in `sprint3_evidence.validation_runs`.
No evidence is promoted to operational inputs or to migration 004's
`optimization_runs` / `optimization_results` tables.

### Responsibility map

| Phase / follow-up | Preserved implementation and current entry point |
| --- | --- |
| 1, 2, 2.5: audit, packaging, schema, requirements | Final report and requirements matrix; existing typed schemas, TOML config/loaders and migration 004. Storing validation results adds migration 005 only. |
| 3, 4: feasibility and deterministic MILP | Existing constraints and vessel intake, direct cost model, deterministic solver and independent oracle; `feasibility` and `deterministic` modes. |
| 5: tide, waiting, lighterage, two-leg transshipment | Existing tide and transfer optimizers, solver, cost calculation and oracle; `transfer` and `closure` modes. |
| 6: frozen LightGBM | Inference remains in Sprint 2; frozen and published forecast adapters remain distinct; `forecast` mode exercises the frozen model. |
| 7, 7.5: joint scenarios, booking, risk and correctness | Existing scenario generator, stochastic solver and separate oracle; `stochastic` mode. |
| 8: acceptance | Same TOML fixture and per-scenario checks; `acceptance` mode. S2 and formal operational acceptance retain their blocked/not-run classifications. |
| 9: B0/B1, replay and sensitivity | Existing calculations and legacy commands; `baseline`, `replay`, `sensitivity`; tests grouped in the evaluation suite. |
| 10: recommendation and explainability | Existing explainer, serializers and versioned contracts; `explainability` mode; tests grouped in the recommendation suite. |
| 11: verification and handover | Existing handover contracts and final report; `all` runs local validation with optional PostgreSQL persistence or exports. |
| Research datasets and closure | Existing vessel/demurrage intake, published Dhamra and lighterage references, and non-operational classifications stay intact; `datasets` and `closure` modes. |

The production module boundaries stay in place: merging the solver with the
oracle would erase verification independence, and merging published forecast
consumption with model inference would couple separate deployment paths.
The validation entry points also remain importable for existing tests and
automation; orchestration and shared CSV writing are consolidated instead.

## Model integrity

```bash
sha256sum FreightForcasting/data/processed/models/quantile_models_capesize.joblib
```

The verified digest is
`8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`.

## Sprint 3 closure supplement

The [closure decision](../../reports/sprint3/SPRINT3_FINAL_REPORT.md#reports-sprint3-sprint3-closure-report-md) and
[pending-task register](../../reports/sprint3/SPRINT3_FINAL_REPORT.md#cleanup-and-integrity) record
current statuses. Published transfer charge components and Dhamra design references
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.

Read the new artifacts by running `.venv/bin/python -m validation.sprint3.port_reference_demo`
and `.venv/bin/python -m validation.sprint3.closure_transfer_cases`. The acceptance
runner writes to `reports/sprint3/closure_acceptance/`, preserving legacy evidence.
Run replay and sensitivity using the unified CLI or their existing module entry points.
