# FreightIQ

**Intelligent Freight Forecasting & Vessel Optimization**

Built by **Team Binary** under **EPAM CoE**.

![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![TimescaleDB](https://img.shields.io/badge/TimescaleDB-time%20series-FDB515)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Jupyter](https://img.shields.io/badge/Jupyter-notebooks-F37626?logo=jupyter&logoColor=white)
![LightGBM](https://img.shields.io/badge/LightGBM-quantile%20regression-2E8B57)

FreightIQ is a research prototype for estimating dry-bulk freight rates and their uncertainty on selected coal trade lanes from Hay Point, Australia, to India. It combines a provenance-aware PostgreSQL/TimescaleDB data layer with a multi-horizon quantile forecasting pipeline. Today's implementation supports historical backtesting and in-memory inference with saved models. Vessel optimization is the next product phase and has no executable component in this repository.

## Problem and objectives

When evaluating when to fix freight, a chartering team needs a view of both the likely rate and the cost of an unfavorable move. A point estimate alone cannot express that range. Route, vessel class and cargo mix also matter, while the underlying market and port records may have different levels of verification.

| Business objectives | Technical objectives |
|---|---|
| Compare freight scenarios by route, vessel class and commodity. | Preserve data lineage and distinguish synthetic, derived and observed values. |
| Quantify upside and downside across decision horizons. | Evaluate Q10, Q50 and Q90 forecasts with chronological holdout and walk-forward tests. |
| Establish the data and forecasting foundation for future vessel selection. | Reuse the same calibrated dataset in PostgreSQL and the forecasting workflow, with verifiable parity. |

## System architecture

```mermaid
flowchart LR
    C["Canonical calibrated freight CSV"] --> I["Sprint 1 schema and ingestion scripts"]
    R["Route, coal and market inputs"] --> I
    I --> DB[("PostgreSQL 16 / TimescaleDB")]
    DB --> V["Read-only SQL checks and evidence"]
    DB --> L["freight_data.py: read-only historical loader"]
    L --> N["Dataset inspection, EDA and feature engineering"]
    N --> F["In-memory feature matrices"]
    F --> P["Processed Parquet artifacts"]
    P --> T["FinalModelTraining.ipynb"]
    T --> M["Saved LightGBM models and calibration offsets"]
    T --> B["Historical backtest and risk/reward exports"]
    F --> S["forecast_inference.py"]
    M --> S
    S --> O["Raw quantiles and calibrated intervals"]
```

### Technology stack

| Layer | Implementation |
|---|---|
| Storage | PostgreSQL 16 and TimescaleDB hypertables for freight and market observations |
| Local deployment | Docker Compose with an initialized schema and a persistent database volume |
| Data access | Python, Psycopg 3 and python-dotenv |
| Analysis and features | Jupyter, pandas, NumPy, Matplotlib and seaborn |
| Forecasting and evaluation | LightGBM quantile regression, scikit-learn metrics and horizon-specific conformal calibration |
| Artifacts | Parquet via PyArrow, joblib model bundle, CSV and JSON reporting outputs |

## Sprint outcomes

### Sprint 1 · Data foundation

- Defined a PostgreSQL/TimescaleDB schema for freight, market observations, ports, berths, trade lanes, ingestion runs and validation. The coal importer creates its trade-volume table when needed.
- Packaged route, freight, Brent and coal ingestion workflows, plus supporting weekly-index tooling and optional research seeds.
- Established composite freight keys, source tracking, repeatable UPSERT behavior and read-only SQL validation.
- Migrated the existing freight records to the calibrated rates while preserving all **14,608** keys, the original reviewed source and ingestion history, and embedded reviewed-generation evidence.
- Retained validation reports, screenshots and the historical reviewed CSV for audit and comparison. [Sprint 1 guide](Data%20Collection/README.md) · [Evidence index](Data%20Collection/07_Test_Evidence/README.md)

### Sprint 2 · Probabilistic forecasting

- Built a pooled multi-horizon forecasting dataset across eight daily series, with chronological train, validation and test partitions.
- Trained and saved LightGBM Q10, Q50 and Q90 models with per-horizon conformal calibration offsets.
- Delivered a historical holdout forecast export, three expanding-window backtest folds and risk/reward snapshots in CSV and JSON.
- Integrated the inspection, EDA and feature notebooks with the read-only database loader. Verified identical CSV- and database-derived feature matrices and all five prediction columns across **160,560** test rows. [Integration validation](Data%20Collection/README.md#integration-validation)

## Dataset and provenance

The Capesize integration adds four synthetic daily series for Hay Point to Paradip and Visakhapatnam. The expanded snapshot contains 21,912 records across 12 scenarios from 2021 through 2025. The table below describes the original canonical input. The separate Capesize CSV carries research provenance, assumed cargo and shared BDI/BPI proxies. [Capesize integration report](CAPESIZE_INTEGRATION_REPORT.md) · [Research dataset](Data%20Collection/08_Code_and_Handover/scripts/capesize/README.md)

| Attribute | Canonical freight snapshot |
|---|---|
| Date coverage | Daily, January 1, 2021 through December 31, 2025 |
| Records | 14,608 rows and 1,826 dates, with eight records per date |
| Series key | `route_id`, `vessel_class`, `commodity` |
| Database primary key | `assessment_date`, `record_id` |
| Trade lanes | Hay Point to Haldia, Paradip and Visakhapatnam |
| Vessel classes and cargoes | Handymax, Supramax and Panamax. Thermal coal and coking coal. |
| Freight target | Synthetic calibrated freight rate in USD per dry metric tonne (USD/DMT) |
| Market inputs to the model | Synthetic BDI and BPI proxies from the calibrated freight snapshot |

**Synthetic data disclosure.** These rates represent modeled scenarios and do not establish actual fixtures, quoted market rates or observed Baltic Exchange levels. The separate weekly index dataset is community-derived and unverified. Brent and coal trade records support the Sprint 1 data foundation. Their fields are absent from the saved model's input schema. Port and berth records and derived distance proxies require independent verification before operational use.

The [canonical calibrated CSV](Data%20Collection/08_Code_and_Handover/scripts/FreightIQ_Freight_Forecasting_2021_2025_Calibrated.csv) is the freight ingestion and parity reference. The [archived reviewed CSV](Data%20Collection/07_Test_Evidence/historical_inputs/FreightIQ_Freight_Forecasting_2021_2025_Reviewed.csv) preserves pre-calibration rates and historical lineage. The calibrated rate is authoritative for modeling. The embedded raw payload retains the reviewed generation data. [Source inventory](Data%20Collection/02_Data_Sources/README.md)

## End-to-end forecasting pipeline

The expanded pipeline reads both freight sources with source-specific validation and trains at 30 and 60 days. It retains the original 30-feature ordering. The workflow below also describes the original Sprint 2 notebook and its 1–60 day reference artifacts.

```mermaid
flowchart TD
    A["Load the calibrated historical series from PostgreSQL"] --> B["Validate keys, schema and daily coverage"]
    B --> C["Group and sort by route, vessel class, commodity and date"]
    C --> D["Compute lagged, rolling, calendar and categorical features"]
    D --> E["Expand to horizons 1 through 60 and attach future labels for evaluation"]
    E --> F["Split by assessment and target dates"]
    F --> G["Fit Q10, Q50 and Q90 LightGBM models on training data"]
    G --> H["Estimate horizon-specific CQR offsets from validation residuals"]
    H --> J["Evaluate held-out dates and expanding-window folds"]
    H --> K["Saved model bundle plus ordered feature matrix"]
    K --> L["In-memory quantiles and calibrated bounds"]
```

### Feature engineering and model contract

Rate-derived features are grouped by series and use prior observations. Target labels are the same series' rates on the target date and are used for training and evaluation. The forecasting notebook expands each assessment into daily horizons from **1 to 60 days**. The reported evaluation focuses on 14, 30 and 60 days.

| Feature family | Inputs |
|---|---|
| Freight history | 1-, 7- and 30-day lags, plus shifted 7- and 30-day rolling means and standard deviations |
| Market proxies | BDI/BPI 1- and 7-day lags, 7-day rolling means and momentum, and the lagged BDI/BPI ratio |
| Freight movements | 7- and 30-day momentum, volatility ratio, 30-day rate z-score and regime-break flag |
| Calendar and segment | Day of week, month, quarter, day of year, weekend flag, route ID, vessel class and commodity |
| Forecast horizon | Integer from 1 to 60, in days |

`ForecastInference.predict()` takes a pandas DataFrame with **29 engineered features plus `horizon`**, in the exact order exposed by `model.feature_columns`. The three segment columns must use pandas categorical types with the levels saved in the model bundle. Dates and target labels are outside the inference input.

The saved bundle contains three LightGBM quantile regressors. Their predictions are sorted row-wise to enforce quantile ordering. Conformalized Quantile Regression (CQR) adjusts the outer bounds using validation residuals by horizon, with **80% nominal coverage**. The calibrated bounds are constrained around the median. Q50 stays unchanged.

| Output column | Meaning |
|---|---|
| `q10_raw`, `q50_pred`, `q90_raw` | Ordered lower, median and upper model predictions in USD/DMT |
| `q10_cal`, `q90_cal` | Calibrated lower and upper bounds in USD/DMT |

### Chronological partitions

Both assessment date and target date must fall within the respective train, validation or test window. The full-length artifact keeps valid cross-year labels for walk-forward evaluation.

| Artifact | Window | Rows |
|---|---|---:|
| `train.parquet` | 2021–2023 | 510,960 |
| `validation.parquet` | 2024 | 161,040 |
| `test.parquet` | 2025 | 160,560 |
| `full_long.parquet` | 2021–2025 | 861,840 |

## Original Sprint 2 evaluation results

### 2025 historical holdout

The following metrics were recalculated from the [saved test forecast Parquet](FreightForcasting/data/processed/forecasts/test_quantile_forecasts.parquet). MAE, RMSE and mean calibrated interval width are in USD/DMT. Coverage is the share of historical targets within the corresponding Q10–Q90 interval.

| Horizon | Rows | Q50 MAE | Q50 RMSE | Q50 MAPE | Raw coverage | Calibrated coverage | Mean calibrated width |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 14 days | 2,808 | 1.004 | 1.361 | 4.66% | 89.46% | 83.65% | 5.909 |
| 30 days | 2,680 | 1.205 | 1.712 | 5.51% | 87.46% | 89.14% | 6.939 |
| 60 days | 2,440 | 1.380 | 1.816 | 6.11% | 86.23% | 97.34% | 8.654 |

### Three-fold expanding-window backtest

Each cell shows **Q50 MAPE / calibrated coverage** from the [walk-forward metrics export](FreightForcasting/data/processed/forecasts/walk_forward_backtest_metrics.csv). Each fold uses earlier dates for fitting and calibration.

| Evaluation year | 14 days | 30 days | 60 days |
|---|---:|---:|---:|
| 2023 | 10.78% / 37.04% | 10.98% / 44.96% | 11.40% / 50.70% |
| 2024 | 7.19% / 53.91% | 9.08% / 42.15% | 10.64% / 29.70% |
| 2025 | 4.67% / 82.94% | 5.53% / 88.51% | 6.10% / 96.89% |

Earlier folds missed the 80% coverage target across all three horizons. The 2025 holdout shows above-nominal coverage, especially at 60 days where intervals were wider. The results describe performance on the synthetic historical benchmark. They provide no estimate of performance on observed freight markets.

## Database-to-ML integration

The read-only loader returns the chronological 21-column DataFrame for the canonical source and the Capesize source when present. It validates the original reviewed-generation payload and the Capesize research payload according to their sources, and rejects duplicate keys, incomplete scenarios and invalid values. Pass `require_capesize=True` to require all 12 scenarios. [Database loader](FreightForcasting/freight_data.py)

The original 14,608 database observations retain their pre-Capesize fingerprint. The 7,304 Capesize records match the research CSV after resolving the source and lane IDs and storing import provenance. Inference accepts ordered features in memory and applies the saved models and calibration. [Inference pipeline](FreightForcasting/forecast_inference.py)

## Repository layout

```text
.
├── README.md
├── Data Collection/
│   ├── 01_Sprint_Plan/                 Historical scope and acceptance criteria
│   ├── 02_Data_Sources/                Source register and provenance
│   ├── 03_Processed_Data/              Weekly indices and cleaned coal references
│   ├── 04_Database/                    Compose, schema and optional SQL seeds
│   ├── 05_Port_and_TradeLane/           Route input and berth reference
│   ├── 06_Validation/                 SQL and Python validation tools
│   ├── 07_Test_Evidence/              Historical evidence and reviewed CSV
│   ├── 08_Code_and_Handover/scripts/  Ingestion, configuration and calibrated CSV
│   ├── README.md
│   └── SPRINT1_ACCEPTANCE_REPORT.md
└── FreightForcasting/
    ├── 01_dataset_inspection (1).ipynb
    ├── 02_EDA.ipynb
    ├── 03_FeatureEngineering.ipynb
    ├── FinalModelTraining.ipynb
    ├── freight_data.py
    ├── forecast_inference.py
    └── data/processed/
        ├── train.parquet, validation.parquet, test.parquet
        ├── full_long.parquet, full_long_manifest.json
        ├── models/quantile_models.joblib
        └── forecasts/
```

## Installation and execution

Use Git and Python 3.13. To create a local database, use Docker Engine or Docker Desktop with Compose v2. Install the pinned project dependencies from the repository root.

```powershell
git clone https://github.com/sambhaviparmar-boop/team-binary.git
cd team-binary
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

On macOS or Linux, activate the environment with `source .venv/bin/activate`. Select this environment's Python interpreter when opening the notebooks in your IDE.

### Configure PostgreSQL

Create a local `.env` in the repository root using your own credentials. Git ignores this file. Set `DATABASE_URL` for Python and set `POSTGRES_PASSWORD` if you use the repository's Compose setup. URL-encode the username and password components in the connection URL where required.

```dotenv
POSTGRES_PASSWORD=your-unique-local-password
DATABASE_URL=postgresql://freightiq:URL-ENCODED-PASSWORD@127.0.0.1:5433/freightiq
```

The repository's Compose setup maps host port **5433** to container port **5432**. If your existing database listens on **5432**, use **5432** in `DATABASE_URL` and skip initialization and ingestion. The shared Python loader resolves the root `.env` from its source path, independent of the working directory. An explicitly configured environment variable takes precedence. A database user with read access to `freight_observations` and `data_sources` is sufficient for the notebook loader.

### Initialize and populate a fresh development database

The following commands start Compose and write data. Use them only with the intended fresh development volume. Compose applies the base schema on first initialization of an empty volume. [Database setup and migration guidance](Data%20Collection/04_Database/README.md)

```powershell
docker compose --env-file .env -f "Data Collection/04_Database/docker-compose.yml" up -d
docker compose --env-file .env -f "Data Collection/04_Database/docker-compose.yml" exec timescaledb pg_isready -U freightiq -d freightiq

python "Data Collection/08_Code_and_Handover/scripts/ingest_route_config.py" --input "Data Collection/05_Port_and_TradeLane/route_configuration.csv"
python "Data Collection/08_Code_and_Handover/scripts/ingest_freight_csv.py" --input "Data Collection/08_Code_and_Handover/scripts/FreightIQ_Freight_Forecasting_2021_2025_Calibrated.csv"
python "Data Collection/08_Code_and_Handover/scripts/ingest_brent_market.py"
python "Data Collection/08_Code_and_Handover/scripts/ingest_coal_trade_volumes.py"
```

For the Compose instance, run the read-only SQL checks from PowerShell. Some checks cover optional Sprint 1 data such as weekly indices and berth seeds, so an instance loaded only with the commands above may have empty results for those checks.

```powershell
Get-Content -Raw -LiteralPath "Data Collection/06_Validation/sql/validation_queries.sql" |
  docker compose --env-file .env -f "Data Collection/04_Database/docker-compose.yml" exec -T timescaledb psql -X -v ON_ERROR_STOP=1 -U freightiq -d freightiq
```

### Run historical Capesize inference

```python
from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, ForecastInference
from FreightForcasting.freight_data import load_freight_observations

observations = load_freight_observations(require_capesize=True)
forecasts = ForecastInference(CAPESIZE_MODEL_PATH).predict_history(observations, "2025-09-01")
print(forecasts.loc[forecasts["vessel_class"].eq("Capesize")])
```

The example uses a historical origin and returns 30- and 60-day Q10, Q50 and Q90 values in USD/DMT. The expanded bundle automatically loads its vessel and horizon calibration artifact. Pass `use_vessel_calibration=False` to reproduce the pooled intervals. Run `python -m FreightForcasting.verify_capesize` to check the saved bundle against the database. The legacy bundle remains available through `ForecastInference()`. [Capesize integration and calibration results](CAPESIZE_INTEGRATION_REPORT.md)

For local milestone verification, use the existing `feat/capesize-integration` checkout and the read-only audit commands in the integration report. The previously inspected 2025 synthetic test set showed Capesize interval overcoverage of 94.63% at 30 days and 92.13% at 60 days against the 80% target. Commercial forecast accuracy and vessel eligibility require separate validation. [Audit and reproduction](CAPESIZE_INTEGRATION_REPORT.md)

## Current limitations and roadmap

| Current limitation | Proposed next step |
|---|---|
| The loader validates a fixed 2021–2025 snapshot. The notebook workflow builds historical features and labels. | Build a point-in-time feature pipeline for live as-of dates and monitor freshness and schema drift. |
| Historical results are based on synthetic scenarios. Backtest coverage varies substantially by year and horizon. | Evaluate on verified freight histories, test other routes and vessel segments, and monitor calibration and error drift. |
| Port, berth and distance references contain assumptions and incomplete verification. | Verify operational constraints, source metadata and route distances before using them for planning. |
| Risk/reward files are historical analytical exports. Their probabilities and signals are heuristic. | Validate decision rules against observed outcomes and define review thresholds for chartering users. |
| Vessel selection and optimization are outside the implemented pipeline. | Develop a separate optimizer using verified vessel capacity, draft and berth constraints, route economics and cost objectives. |
| Execution is local and notebook-led. | Add reproducible environments, automated data and model checks, then consider a service interface once the forecasting workflow is validated. |

## Team Binary contributors

Team Binary credits everyone who contributed to FreightIQ, including work on research, data provenance, validation, documentation and project coordination. 
