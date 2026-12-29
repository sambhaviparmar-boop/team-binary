# FreightIQ Sprint 3 Runbook

## Environment

Supported: Python 3.13. Create and activate the repository virtual environment for the current shell. The command examples below use the platform-neutral `python` name after activation.

```bash
# macOS Terminal
python3.13 -m venv .venv
source .venv/bin/activate
```

```powershell
# Windows PowerShell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Then, on either platform:

```bash
python -m pip install -r requirements.txt
python -m pip install -r sprint3/requirements.txt
python -m pip check
```

## Offline tests

```bash
python -m pytest -v sprint3/tests
python -m compileall -q sprint3
```

## Demonstrations

```bash
python -m sprint3.validation.run --mode all
python -m sprint3.validation.run --mode replay --export-dir verification_output/freightiq-replay
python -m sprint3.validation.run --help
```

The unified command does not overwrite repository reports or contract examples.
It emits JSON and optionally exports JSON and CSV for tabular checks. The
datasets mode expects the local screened vessel and demurrage data described in
the final report; use `--demurrage-id` to select a specific research record.
Choose exactly one action: `--mode`, `--archive-existing REPORT_DIR`, or
`--retrieve EVIDENCE_ID`. The `--mode` choices are `deterministic`,
`transfer`, `forecast`, `stochastic`, `acceptance`, `baseline`, `replay`,
`sensitivity`, `datasets`, `explainability`, `feasibility`, `closure`, and
`all`. Use `--export-dir` to save exports and `--persist` only when you
intend to save new evidence to the configured database.
The published-forecast procurement demo remains a separate command because it
requires a verified publication and its dedicated read-only research connection.
The standalone demos retain their behavior and write under the relocated
Sprint 3 directories. Use the unified CLI if you want to leave checked-in
examples and historical reports untouched.

```bash
python -m sprint3.validation.feasibility_demo
python -m sprint3.validation.deterministic_demo
python -m sprint3.validation.transfer_optimization_demo
python -m sprint3.validation.forecast_optimization_demo
python -m sprint3.validation.stochastic_optimization_demo
python -m sprint3.validation.run_acceptance_scenarios
python -m sprint3.validation.baseline_comparison_demo
python -m sprint3.validation.explainable_optimization_demo
python -m sprint3.validation.market_replay
python -m sprint3.validation.sensitivity_analysis
python -m sprint3.validation.closure_transfer_cases
python -m sprint3.validation.vessel_dataset_demo
python -m sprint3.validation.demurrage_dataset_demo --demurrage-id DEM-0000000002
python -m sprint3.validation.port_reference_demo
python -m sprint3.validation.published_forecast_procurement_demo
python sprint3/database/validate_sprint3_datasets.py --output-dir verification_output/freightiq-datasets
```

The [source snapshots and processed references](../data/) are separate from
the shared Sprint 1 data. The default dataset-validation output is
`sprint3/data/processed/`; pass `--output-dir` to verify without overwriting
existing files. The staging exporter emits SQL to stdout; it does not connect
to PostgreSQL.

## Reviewer dashboard

```bash
python -m pip install -r sprint3/demo/requirements-demo.txt
python -m streamlit run sprint3/demo/app.py --server.port 8503 --server.address 127.0.0.1
```

From the demo directory, use
`python -m streamlit run app.py --server.port 8503 --server.address 127.0.0.1`.
This also loads the theme on checkouts that do not support Git symlinks.

## Database

The existing isolated container is named `freightiq-verification-db` and
normally maps port 55433. Start it only for read-only verification:

```bash
docker start freightiq-verification-db
python -m FreightForcasting.verify_capesize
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

python -m sprint3.validation.run --mode all --persist
python -m sprint3.validation.run --archive-existing sprint3/reports
python -m sprint3.validation.run --retrieve YOUR_EVIDENCE_ID --export-dir verification_output/freightiq-evidence
```

Windows PowerShell (PowerShell 7 recommended):

```powershell
$sql = Get-Content -Raw -Encoding utf8 'Data Collection/04_Database/sql/005_sprint3_validation_evidence.sql'
$sql | docker compose --env-file .env -f 'Data Collection/04_Database/docker-compose.yml' exec -T timescaledb psql -X -v ON_ERROR_STOP=1 -U freightiq -d freightiq
python -m sprint3.validation.run --mode all --persist
python -m sprint3.validation.run --archive-existing sprint3/reports
python -m sprint3.validation.run --retrieve YOUR_EVIDENCE_ID --export-dir verification_output/freightiq-evidence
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
python -c "import hashlib,pathlib; p=pathlib.Path('FreightForcasting/data/processed/models/quantile_models_capesize.joblib'); print(hashlib.sha256(p.read_bytes()).hexdigest())"
```

The verified digest is
`8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`.

## Sprint 3 closure supplement

The [closure decision](../reports/SPRINT3_FINAL_REPORT.md#reports-sprint3-sprint3-closure-report-md) and
[pending-task register](../reports/SPRINT3_FINAL_REPORT.md#cleanup-and-integrity) record
current statuses. Published transfer charge components and Dhamra design references
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.

Read the new artifacts by running `python -m sprint3.validation.port_reference_demo`
and `python -m sprint3.validation.closure_transfer_cases`. The acceptance
runner writes to `sprint3/reports/closure_acceptance/`, preserving legacy evidence.
Run replay and sensitivity using the unified CLI or their existing module entry points.
