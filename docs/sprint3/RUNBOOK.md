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

## Model integrity

```bash
sha256sum FreightForcasting/data/processed/models/quantile_models_capesize.joblib
```

The verified digest is
`8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`.

## Sprint 3 closure supplement

The [closure decision](../../reports/sprint3/SPRINT3_CLOSURE_REPORT.md) and
[pending-task register](../../reports/sprint3/PENDING_TASK_REGISTER.csv) record
current statuses. Published [transfer charge components](../../reports/sprint3/LIGHTERAGE_DATASET_ANALYSIS.md)
and [Dhamra design references](../../reports/sprint3/DHAMRA_TRANSSHIPMENT_DATA_REPORT.md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.

Read the new artifacts by running `.venv/bin/python -m validation.sprint3.port_reference_demo`
and `.venv/bin/python -m validation.sprint3.closure_transfer_cases`. The acceptance
runner writes to `reports/sprint3/closure_acceptance/`, preserving legacy evidence.
Run replay and sensitivity using their existing module entry points. The
[deployment approval package](../../reports/sprint3/PENDING_APPROVALS.md) is
read-only guidance until approved.
