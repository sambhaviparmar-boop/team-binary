# FreightIQ

FreightIQ forecasts synthetic dry-bulk coal freight rates from Hay Point to Haldia, Paradip and Visakhapatnam. The PostgreSQL/TimescaleDB snapshot covers 2021–2025 with 21,912 daily observations across 12 route, vessel class and commodity scenarios. Eight scenarios cover Handymax, Supramax and Panamax. Capesize adds four scenarios and 7,304 observations for thermal and coking coal to Paradip and Visakhapatnam. The append preserved the original 14,608 observations.

The active Capesize benchmark serves Q10, Q50 and Q90 at 30 and 60 days. The notebooks train a separate **experimental 1–60-day candidate**. The no-argument inference API still loads the legacy eight-scenario bundle.

## Sprint 2 acceptance status

**Implementation is complete. Formal acceptance remains pending.** The milestone calls for less than 8% MAPE on 30-day forecast windows and validated 80% prediction intervals. The table uses forecasts made exactly 30 days ahead.

| Saved bundle | 2025 holdout day-30 MAPE | Holdout day-30 coverage | Walk-forward day-30 MAPE, sample-weighted | Folds below 8% | Walk-forward day-30 coverage, sample-weighted |
|---|---:|---:|---:|---:|---:|
| Legacy default, eight scenarios | 5.51% | 89.14% | 8.53% | 1 of 3 | 58.52% |
| Frozen Capesize, 12 scenarios | 5.58% | 90.05% | — | — | — |
| Experimental 1–60-day Capesize, 12 scenarios | 5.50% | 91.24% | 7.57% | 2 of 3 | 83.69% |

The default model misses the backtested day-30 MAPE target. The frozen bundle has one retrospective holdout and no saved multi-fold evaluation. The candidate’s day-30 coverage ranged from 69.32% to 91.24% across folds. Its sample-weighted MAPE across horizons 1–30 was 6.47%, compared with 5.29% for lag-1 persistence. The mentor still needs to confirm the horizon, fold aggregation, and coverage rules for sign-off. Evaluation uses synthetic research data and does not establish real-world forecasting accuracy. [Legacy fold results](FreightForcasting/data/processed/forecasts/walk_forward_backtest_metrics.csv) · [Frozen calibration](FreightForcasting/data/processed/capesize_evaluation/interval_calibration_metrics.csv) · [Candidate fold results](FreightForcasting/data/processed/capesize_h1_h60/walk_forward/metrics.csv)

```mermaid
flowchart LR
    A["Canonical and Capesize research CSVs"] --> B["Sprint 1 ingestion and provenance"]
    B --> C["Read-only TimescaleDB loader"]
    C --> I["Dataset inspection and EDA"]
    C --> E["Point-in-time features and chronological splits"]
    E --> P["Train, validation and test Parquet files"]
    P --> F["Notebook training and 2024 interval calibration"]
    F --> G["Saved LightGBM model and calibration JSON"]
    G --> H["Historical inference and verification"]
```

## Repository layout

| Main folder | Ownership |
|---|---|
| [Data Collection/](Data%20Collection/) | Sprint 1 data warehouse and centralized SQL migrations |
| [FreightForcasting/](FreightForcasting/) | Sprint 2 forecasting, frozen models and research publications |
| [sprint3/](sprint3/) | Sprint 3 optimization, data, contracts, validation, tests and reviewer demo |
| [infra/](infra/) | Shared research database and Docker infrastructure |

| Path | Responsibility |
|---|---|
| `Data Collection/01_Sprint_Plan` through `03_Processed_Data` | Sprint plan, source notes and market and trade research data |
| `Data Collection/04_Database` through `07_Test_Evidence` | Compose, SQL, route/berth references, validators and historical evidence |
| `Data Collection/08_Code_and_Handover/scripts` | Database configuration, importers, freight CSVs and Capesize generation |
| `FreightForcasting/notebooks/` | Five notebooks grouped by data understanding, feature engineering, candidate training and evaluation |
| `FreightForcasting/` | Student guide, read-only data loader, saved-model inference, shared point-in-time features and an optional verifier |
| `FreightForcasting/data/processed/models/` and `capesize_evaluation/` | Frozen Capesize bundle and matching calibration, legacy Sprint 2 bundle and frozen evaluation evidence |
| `FreightForcasting/data/processed/capesize_h1_h60/` | Experimental candidate model, calibration and evaluation artifacts |
| `FreightForcasting/data/processed/` and `forecasts/` | Legacy feature snapshots and forecast exports, including the risk/reward matrix |

[Capesize integration, migration and rollback](CAPESIZE_INTEGRATION_REPORT.md) · [Data sources and validation evidence](Data%20Collection/README.md)

For the FreightForcasting folder map, notebook sequence, automation flow and
code-reading order, see the [student guide](FreightForcasting/README.md).

## Reproduce the mentor demo

Use a fresh PowerShell window in the repository root with 64-bit Python 3.13. The six reviewer presets and historical CSV forecasts use the tracked synthetic CSVs, models and calibration. No database, private ledger, training or notebook execution is required for that path.

```powershell
py -3.13 -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt -r sprint3/requirements.txt -r sprint3/demo/requirements-demo.txt
& $py -m pip check
& $py -m sprint3.validation.run --mode deterministic
& $py -m sprint3.validation.run --mode stochastic
& $py -m streamlit run sprint3/demo/app.py --server.address 127.0.0.1 --server.port 8503 --server.headless true
```

Open [the dashboard](http://127.0.0.1:8503), choose a reviewer scenario, load it and run optimization. For stochastic runs start with the CSV source. Use Ctrl+C to exit. The historical database, synchronized publications and optional validation evidence have separate prerequisites. Missing evidence must remain unavailable.

### Fresh historical database for forecasting

For an existing approved database, configure only its read-only `DATABASE_URL` and run the final verifier. **Never run initialization on a populated database.** For a new local instance use Docker Compose v2 on an isolated development host. The historical Compose file publishes port 5433 on all interfaces. Restrict host access. Check port, project name and volume availability first. Use a fresh shell without inherited database variables. Create the root `.env` from [historical.env.example](infra/research/historical.env.example) without replacing any existing file. Replace both placeholders privately with the same strong password, URL-encoded in the DSN. Stop on any failed command.

```powershell
$py = '.\.venv\Scripts\python.exe'
$dc = @('compose','--env-file','.env','-p','fiq-fresh','-f','Data Collection/04_Database/docker-compose.yml')
docker @dc up -d --wait
$scripts = 'Data Collection/08_Code_and_Handover/scripts'
& $py "$scripts/ingest_route_config.py" --input "Data Collection/05_Port_and_TradeLane/route_configuration.csv"
& $py "$scripts/ingest_freight_csv.py" --input "$scripts/FreightIQ_Freight_Forecasting_2021_2025_Calibrated.csv"
foreach ($file in '002_seed_berths_research.sql','003_extend_derived_distance_proxies.sql') {
    Get-Content -Raw "Data Collection/04_Database/sql/$file" | docker @dc exec -T timescaledb psql -X -v ON_ERROR_STOP=1 -U freightiq -d freightiq
    if ($LASTEXITCODE) { throw "Historical SQL failed" }
}
$fp = & $py -m infra.research.check_fresh_import
if ($LASTEXITCODE -or $fp -notmatch '^[a-f0-9]{32}$') { throw "Fresh import mismatch" }
# Only on the approved fresh target, after checking the database and CSV comparison.
& $py "$scripts/ingest_capesize.py" --apply --expected-database freightiq --expected-baseline $fp
& $py -m FreightForcasting.verify_capesize
```

Compose initializes schema 001 on an empty volume. The read-only fresh-import check compares 14,608 original rows with the authenticated CSV, excluding generated IDs and import timestamps. The full-row fingerprint includes those database-specific fields. For an archive restore follow the [original restoration procedure](CAPESIZE_INTEGRATION_REPORT.md) with its independently verified fingerprint. After import switch application access to a read-only account with SELECT on freight observations, data sources and ingestion runs. Expect 21,912 rows, 12 scenarios, 24 expanded predictions and 480 legacy predictions. See [Sprint 1 handover](Data%20Collection/08_Code_and_Handover/README.md) for other datasets.

### Optional rolling research and synchronized forecasts

All rolling outputs are **RESEARCH_ONLY_UNAPPROVED_SIMULATION**. No market accuracy, statistical acceptance or operational admission is implied. Obtain the authenticated 2026-12-05 V2 package from the team custodian. Its redistribution is pending approval. Place only `synthetic_freight_extension.csv`, `generator_checkpoint.json` and `generation_manifest.json` in `FreightForcasting/data/simulated_live/2026-12-05-v2/`. Do not regenerate, edit or merge it with another ledger. The following check validates all three SHA-256 pins and both specifications. Stop on mismatch.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -c "from FreightForcasting.automation.observations import build_generator; build_generator(); print('V2 pins verified')"
if ($LASTEXITCODE) { throw "V2 verification failed" }
& $py -m FreightForcasting.automation.main --status
# On a new authorized local workspace only, once a complete frozen day is available
& $py -m FreightForcasting.automation.main --once
```

The seed covers 4,068 observations through 5 December 2026. Real-clock publication starts with the 6 December origin and catches up through the current Kolkata day. Each origin uses the previous day's cutoff. The dashboard offers local and synchronized sources separately. Late retrospective batches cannot be used before their actual availability. Fresh ledgers have new publication identities and cannot reproduce private archival seals.

Follow [isolated research setup](infra/research/README.md) for migrations, role credentials, sync, projection access and checks. Start schedulers only once per authorized environment in **separate** foreground shells after successful one-time runs. The publisher runs at 00:15 and sync at 00:30 Asia/Kolkata. Both reconcile on startup. Stop each with Ctrl+C.

```powershell
# Publisher shell
.\.venv\Scripts\python -m FreightForcasting.automation.scheduler
```

```powershell
# Sync shell
. .\infra\research\load-env.ps1
$ledger = (Resolve-Path 'FreightForcasting/data/simulated_live/ledger/rolling_research_v2').Path
.\.venv\Scripts\python -m FreightForcasting.simulated_live.database.sync_scheduler --enable --workspace $ledger
```

### Evidence limits

The scoped synthetic demo is reproducible. Full evidence acceptance and operational use remain blocked. The accepted regression run had 371 passes and eight missing-input failures. The [evidence register](infra/research/EVIDENCE.md) lists each one. Full published-adapter tests require an eligible same-day local publication and a synchronized projection. Run database mutation tests only on disposable clusters. Never substitute new hashes or regenerated evidence.

## Run the notebooks in VS Code

1. Enable the Python and Jupyter extensions in VS Code and confirm the root `.env` points at the migrated database.
2. Notebooks 3–5 share a run directory. For a replay, choose a fresh path under the system temporary directory and leave it absent so notebook 3 can create it.

   ```powershell
   $env:FREIGHTIQ_NOTEBOOK_RUN_DIR = Join-Path $env:TEMP ("freightiq-notebook-" + [guid]::NewGuid().ToString("N"))
   Write-Output $env:FREIGHTIQ_NOTEBOOK_RUN_DIR
   ```

3. Close any running VS Code instance. Open the repository folder in VS Code from the PowerShell session that sets `FREIGHTIQ_NOTEBOOK_RUN_DIR` so the kernels inherit it. In each notebook, use **Select Kernel** to choose the project Python environment.
4. Restart the kernel, run all cells, and save each notebook in this order:

   1. [Inspect the dataset](FreightForcasting/notebooks/01_data_understanding/01_dataset_inspection.ipynb). Check 21,912 observations and 12 complete scenarios.
   2. [Explore freight rates](FreightForcasting/notebooks/01_data_understanding/02_exploratory_data_analysis.ipynb). Review trends, group averages, index correlations and volatility.
   3. [Build features and targets](FreightForcasting/notebooks/02_feature_engineering/01_feature_engineering_and_splits.ipynb). This notebook calculates the features and writes `train.parquet`, `validation.parquet`, and `test.parquet` for horizons 1–60. The validation file labels the selection and calibration stages. The separate `full_long.parquet` retains labeled rows across the fixed split boundaries for the walk-forward backtest.
   4. [Train and calibrate the experimental candidate](FreightForcasting/notebooks/03_model_training_experiments/01_quantile_candidate_training_and_calibration.ipynb). This notebook reads those three files, trains and calibrates the candidate models, and reloads the saved bundle for historical inference. The run directory's `models/` folder contains the candidate bundle, its interval-calibration JSON, `test_metrics.csv` for the matched day-30/day-60 comparison, `horizon_metrics.csv` for the full lag-1 comparison, and `historical_inference.csv`. This is not the active frozen model.
   5. [Run walk-forward backtesting](FreightForcasting/notebooks/04_model_evaluation/01_walk_forward_backtesting.ipynb). This notebook reads `full_long.parquet` and evaluates three expanding-window folds. It can also run independently using an existing copy of that Parquet file.

Use a new path for each complete replay. The notebooks allow writes to the designated project candidate directory or a fresh subdirectory of the system temporary folder. They reject existing output destinations.

To execute from PowerShell and save notebook copies outside the checkout:

```powershell
$runRoot = Join-Path $env:TEMP ("freightiq-notebook-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $runRoot | Out-Null
$env:FREIGHTIQ_NOTEBOOK_RUN_DIR = Join-Path $runRoot "artifacts"
$notebookOutput = Join-Path $runRoot "notebooks"
$notebooks = @(
    "FreightForcasting/notebooks/01_data_understanding/01_dataset_inspection.ipynb",
    "FreightForcasting/notebooks/01_data_understanding/02_exploratory_data_analysis.ipynb",
    "FreightForcasting/notebooks/02_feature_engineering/01_feature_engineering_and_splits.ipynb",
    "FreightForcasting/notebooks/03_model_training_experiments/01_quantile_candidate_training_and_calibration.ipynb",
    "FreightForcasting/notebooks/04_model_evaluation/01_walk_forward_backtesting.ipynb"
)
foreach ($notebook in $notebooks) {
    python -m nbconvert --to notebook --execute --output-dir "$notebookOutput" --ExecutePreprocessor.timeout=900 "$notebook"
    if ($LASTEXITCODE -ne 0) { throw "Notebook failed: $notebook" }
}
```

## Verify data and run saved-model inference

Run the read-only checks from the repository root. The Capesize verifier compares the live database with the research CSVs and checks the frozen Capesize and legacy forecasts.

```powershell
python "Data Collection/08_Code_and_Handover/scripts/capesize/validate_capesize_data.py"
python "Data Collection/06_Validation/scripts/validate_db.py" --expect-capesize --read-only
python -m FreightForcasting.verify_capesize
```

For a historical forecast using the frozen model:

```python
from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, ForecastInference
from FreightForcasting.freight_data import load_freight_observations

history = load_freight_observations(require_capesize=True)
forecast = ForecastInference(CAPESIZE_MODEL_PATH).predict_history(history, "2025-09-01")
print(forecast[["route_id", "vessel_class", "commodity", "target_date", "q10_cal", "q50_pred", "q90_cal"]])
```

`ForecastInference` loads the model's matching calibration JSON automatically. Use `use_vessel_calibration=False` to reproduce the pooled intervals. `predict_history()` builds point-in-time features from dated observations. `predict()` accepts the 30 engineered columns in the model's saved order.

## Model evaluation

The Capesize models train three LightGBM quantile regressors on 2021–2023. January–June 2024 selects boosting iterations, July–December 2024 calibrates the intervals, and 2025 is the retrospective test. The legacy model uses the same 2024 validation rows for early stopping and calibration. Origins and targets stay in the same window. Freight and market lag features use observations available before the origin date. The lag-1 baseline uses the latest available freight rate and calibrates its interval on the same validation period as the Capesize models.

| 2025 test, all scenarios | Day 30 Q50 MAPE | Day 60 Q50 MAPE | Day 30 interval coverage | Day 60 interval coverage |
|---|---:|---:|---:|---:|
| Frozen Capesize bundle | 5.58% | 6.70% | 90.05% | 91.58% |
| Experimental 1–60-day candidate | 5.50% | 6.67% | 91.24% | 92.87% |
| Lag-1 persistence | 6.60% | 7.70% | 78.91% | 81.34% |

The comparison uses the same 4,020 day-30 and 3,660 day-60 rows for all methods. The full evaluation includes pinball loss, MAE, RMSE, average interval width and quantile crossings. [Matched comparison](FreightForcasting/data/processed/capesize_h1_h60/models/test_metrics.csv) · [All-horizon metrics](FreightForcasting/data/processed/capesize_h1_h60/models/horizon_metrics.csv)

| Synthetic 2025 metric | 30 days | 60 days |
|---|---:|---:|
| Overall Q50 MAPE | 5.58% | 6.70% |
| Capesize Q50 MAPE | 6.71% | 8.53% |
| Pooled Capesize interval coverage | 65.52% | 69.43% |
| Vessel-calibrated Capesize interval coverage | 94.63% | 92.13% |

The active Capesize intervals overcover the nominal 80% target. The calibration preserves Q50 and all predictions for the original eight scenarios. The evaluated forecast rates and market indices are synthetic. Commercial forecast accuracy needs independent observed data, and vessel eligibility requires verification of draft, tides, berth limits and terminal acceptance. [Full active-model evaluation](FreightForcasting/data/processed/capesize_evaluation/interval_calibration_metrics.csv)

### 60-horizon candidate

The full-horizon audit found material performance weaknesses. Overall MAPE is higher than lag-1 persistence at horizons 1–7. Overall Q90 pinball loss is higher at all 60 horizons, and interval coverage ranges from 88.31% to 95.04% against a nominal 80%. This kept the candidate separate from the active bundle. It supports all 60 horizons for explicit inference, with pooled offsets and additional Capesize tail offsets for every horizon. Use the candidate path below to load it. [Horizon-wise metrics](FreightForcasting/data/processed/capesize_h1_h60/models/horizon_metrics.csv) · [Matched day-30/day-60 metrics](FreightForcasting/data/processed/capesize_h1_h60/models/test_metrics.csv)

```python
from pathlib import Path
from FreightForcasting.forecast_inference import ForecastInference

candidate_path = Path("FreightForcasting/data/processed/capesize_h1_h60/models/quantile_models_capesize_h1_h60_experiment.joblib")
candidate = ForecastInference(candidate_path)
```

## Walk-forward backtesting

Notebook 5 expands training history across three folds. Each fold uses January–June of the preceding year for early stopping and July–December for interval calibration. The 2025 fold matched the saved candidate's tree models and all 360 holdout metric rows. The 2024 fold had the weakest overall coverage, ranging from 57.90% to 80.16% across horizons. [Walk-forward notebook](FreightForcasting/notebooks/04_model_evaluation/01_walk_forward_backtesting.ipynb)

| Test year | Training years | Validation year | Test rows |
|---|---|---:|---:|
| 2023 | 2021 | 2022 | 240,840 |
| 2024 | 2021–2022 | 2023 | 241,560 |
| 2025 | 2021–2023 | 2024 | 240,840 |

### Run notebook 5 on its own

Use an existing `full_long.parquet` generated by notebook 3. The standalone run fits fresh models for each fold and uses the committed candidate artifacts to check Fold 3. With that Parquet available, it runs independently of notebook 4 and without a database connection.

From the repository root in PowerShell, replace the example source path with your existing Parquet file:

```powershell
$sourceParquet = "C:\path\to\full_long.parquet"
$runRoot = Join-Path $env:TEMP ("freightiq-backtest-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $runRoot | Out-Null
Copy-Item -LiteralPath $sourceParquet -Destination (Join-Path $runRoot "full_long.parquet") -ErrorAction Stop
$env:FREIGHTIQ_NOTEBOOK_RUN_DIR = $runRoot
$notebookOutput = Join-Path $runRoot "notebooks"
python -m nbconvert --to notebook --execute --output-dir "$notebookOutput" --ExecutePreprocessor.timeout=900 "FreightForcasting/notebooks/04_model_evaluation/01_walk_forward_backtesting.ipynb"
if ($LASTEXITCODE -ne 0) { throw "Walk-forward backtest failed." }
```

For VS Code, use the same run directory and start a fresh kernel that inherits `FREIGHTIQ_NOTEBOOK_RUN_DIR`, then select **Run All** in notebook 5. The notebook creates `walk_forward/` inside the run directory and requires that output folder to be absent before replay. It exports `predictions.parquet`, `metrics.csv`, `mape_summary.csv`, and `fold_windows.csv`. The recorded run produced 723,240 row-level predictions and 1,080 metric rows. [Committed fold windows](FreightForcasting/data/processed/capesize_h1_h60/walk_forward/fold_windows.csv) · [Committed fold metrics](FreightForcasting/data/processed/capesize_h1_h60/walk_forward/metrics.csv)

Team Binary developed FreightIQ under the EPAM Center of Excellence program.

## Sprint 3 optimization

Sprint 3 provides deterministic and stochastic optimization, independent oracle
checks, and synthetic validation demos. The [step-wise package map](sprint3/reports/SPRINT3_FINAL_REPORT.md#step-wise-optimization-package)
follows Cargo Request → Reference Data → Physical Feasibility → Transportation
Alternatives → Freight Forecasting → Cost and Uncertainty → Optimization →
Independent Verification → Final Recommendation. This is a navigation guide,
not a mandatory runtime sequence; stages share schemas and other helpers.
See the [runbook](sprint3/docs/RUNBOOK.md),
[demo guide](sprint3/validation/README.md), and [current blockers](sprint3/reports/SPRINT3_FINAL_REPORT.md#final-blocker-register-archive).
With the private snapshots and synchronized research settings loaded, run `python -m pytest -v sprint3/tests` in the activated environment.
The full `python -m sprint3.validation.run --mode all` includes private dataset demos.

The vessel and demurrage CSVs are development-only research data. See the
[dataset runbook](sprint3/docs/RUNBOOK.md) for processing commands and the
[dataset evidence](sprint3/reports/SPRINT3_FINAL_REPORT.md#dataset-extension)
for the differences between screened data and operational inputs.

For final Sprint 3 status see the [closure decision](sprint3/reports/SPRINT3_FINAL_REPORT.md#reports-sprint3-sprint3-closure-report-md),
[acceptance execution-depth audit](sprint3/reports/SPRINT3_FINAL_REPORT.md#final-acceptance-report-archive) and
[pending approvals](sprint3/reports/SPRINT3_FINAL_REPORT.md#final-blocker-register-archive). Private reference
snapshots and row-level derivatives stay local pending redistribution approval.
