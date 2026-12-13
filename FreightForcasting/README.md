# FreightForcasting: student guide

FreightIQ's forecasting inputs and outputs are synthetic research data. The
active Capesize inference path uses an existing frozen LightGBM model and
calibration file; the experimental 1–60-day candidate in the notebooks is a
separate artifact. Neither represents operational market data.

## Folder map

```text
FreightForcasting/
├── notebooks/                     # Ordered data-to-model learning sequence
│   ├── 01_data_understanding/
│   ├── 02_feature_engineering/
│   ├── 03_model_training_experiments/
│   └── 04_model_evaluation/
├── automation/                    # Daily CLI, scheduler, pipeline and storage
│   ├── main.py
│   ├── config.py
│   ├── scheduler.py
│   ├── pipeline.py
│   ├── observations.py
│   ├── storage.py
│   └── README.md
├── research/historical_trial.py   # Historical holdout experiment
├── data/
│   ├── processed/                 # Frozen models, calibration, datasets and evaluations
│   └── simulated_live/            # Frozen synthetic release and separate research ledger
├── simulated_live/
│   ├── automation/                # Compatibility imports and existing tests
│   ├── database/                  # Optional isolated PostgreSQL integration
│   ├── specs/v2/                  # Pinned synthetic-generation specification
│   └── *.py                       # Generator, inference and Phase 2 research modules
├── freight_data.py                # Existing historical observation loader
├── freight_features.py            # Shared point-in-time model features
├── forecast_inference.py          # Saved model loading and prediction
└── verify_capesize.py             # Read-only model/data verification
```

The historical trial has a research location and retains its original module
entry point. The daily automation implementation lives in the top-level
`automation/` package. The old `simulated_live.automation` imports and
commands remain available for existing integrations.

## Machine-learning workflow

1. The source loader in `freight_data.py` reads the approved historical
   observations.
2. The [notebooks](notebooks/README.md) inspect the data, explore trends,
   engineer features and evaluate candidate models. Feature generation uses
   `freight_features.py`; lag and rolling features are based only on earlier
   observations.
3. The training notebook builds an experimental 1–60-day quantile candidate.
   The frozen model files under `data/processed/models/` are separate and are
   not retrained by the automation.
4. `forecast_inference.py` loads a saved LightGBM bundle and matching
   calibration. The research inference wrapper is
   `simulated_live/inference.py`; it validates the input window, categories,
   feature order, horizons and forecast contract.

### Generation and forecasting files

| File | Purpose |
|---|---|
| `simulated_live/provider.py` | Shared observation fields, dates, paths and checksums. |
| `simulated_live/historical.py` | Historical inputs and frozen boundary preparation. |
| `simulated_live/joint_freight.py` | Joint freight dynamics used by the generator. |
| `simulated_live/statistics.py` | Statistical calculations shared by generation and review. |
| `simulated_live/synthetic_provider.py` | Sequential deterministic synthetic observations. |
| `simulated_live/generate_extension.py` | Generator checkpoint, replay, locking and file publication. |
| `simulated_live/validate_extension.py` | Structural validation and historical comparison. |
| `simulated_live/csv_provider.py` | Checksum-verified historical and V2 observation windows. |
| `simulated_live/forecast_contract.py` | Forecast fields, source classification and research admission. |
| `freight_data.py` | Historical data loading and scenario definitions. |
| `freight_features.py` | Point-in-time features and their model input order. |
| `forecast_inference.py` | Model and calibration loading and prediction. |
| `simulated_live/inference.py` | Window checks and date-independent 30/60-day scoring. |
| `simulated_live/run_inference.py` | Offline CSV forecast export CLI. |

These runtime files retain their original locations. The generator and
validator also support historical research commands, and other packages use
their current imports and file-relative paths.

## Synthetic data and daily automation

The deterministic V2 generator is implemented by
`simulated_live/synthetic_provider.py`. It reads pinned history and the V2
specification, and `simulated_live/validate_extension.py` checks observation
structure and provenance. The daily flow is:

```mermaid
flowchart LR
    A["Manual CLI"] --> B["automation/main.py or the legacy CLI"]
    B --> C["automation/pipeline.py and workspace lock"]
    K["00:15 scheduler"] --> C
    C --> D["automation/observations.py"]
    D --> E["V2 synthetic provider and structural validation"]
    E --> F["Point-in-time features and frozen inference"]
    F --> G["30/60-day Q10, Q50, Q90 forecasts"]
    G --> H["automation/storage.py: immutable batches, manifests and run logs"]
    H --> I["Optional separate database synchronization"]
    I --> J["Sprint 3 research projection"]
```

Every simulated forecast remains
`RESEARCH_ONLY_UNAPPROVED_SIMULATION`; V2 remains statistically unapproved.
The scheduler is not an operational admission path.

### Automation files

| File | Purpose |
|---|---|
| `automation/main.py` | Manual `--once`, `--status`, `--as-of` and `--workspace` CLI. |
| `automation/config.py` | Workspace, pinned input hashes and Asia/Kolkata schedule values. |
| `automation/scheduler.py` | Foreground publisher scheduler; starts with catch-up and runs at 00:15 Asia/Kolkata. |
| `automation/pipeline.py` | Coordinates locking, observation catch-up, validation, inference, publication and run status. |
| `automation/observations.py` | Observation revision creation, integrity checks and recovery. |
| `automation/storage.py` | Atomic immutable forecast publication, manifests and run logs. |
| `simulated_live/automation/demo.py` | Demonstrates sequential runs, missed-day catch-up and idempotent replay. |

Observation revisions are kept under the selected research workspace.
Forecast batches and their manifests are immutable; repair uses the original
sealed publication rather than rescoring it, preserving original timestamps.

## Database and downstream integration

Database synchronization is separate from forecast publication. The database
scheduler defaults to 00:30 Asia/Kolkata. It must not be combined with or used
to change the publisher's 00:15 schedule.

- `simulated_live/database/ledger_reader.py` verifies observation and
  execution snapshots.
- `simulated_live/database/forecast_ledger_reader.py` verifies sealed
  forecast batches.
- `simulated_live/database/sync.py` synchronizes observation and execution
  records.
- `simulated_live/database/forecast_sync.py` separately archives forecasts.
- `simulated_live/database/sync_worker.py` coordinates the separate write
  stages.
- `simulated_live/database/sync_scheduler.py` schedules database
  reconciliation.
- `simulated_live/database/sync_lock.py` protects synchronization ownership
  and recovery.
- `simulated_live/database/sync_health.py` reports read-only health.
- `simulated_live/database/provider.py` supplies verified isolated database
  observations.
- `simulated_live/database/forecast_projection.py` provides the Sprint 3
  read-only research projection.

SQL migrations stay under `simulated_live/database/sql/`. Database tests
require an explicitly configured disposable research database; never point
these commands at an operational database.

The Phase 2 research tools include these experiments and reviews:

| Module | Purpose |
|---|---|
| `acceptance_review.py` | Reproduces the frozen acceptance screen and V2 ensemble review. |
| `acceptance_uncertainty.py` | Bootstrap sensitivity for persistence statistics. |
| `acceptance_plots.py` | Renders acceptance and ensemble diagnostic charts. |
| `research/historical_trial.py` | Compares generator designs on a historical holdout. The old `simulated_live.historical_trial` module remains available. |
| `persistence_trial.py` | Evaluates alternative persistence fits on historical folds. |
| `persistence_diagnostics.py` | Compares persistence findings across archived releases. |

## Commands

Run from the repository root with the project's already-configured Python:

```powershell
$trial = Join-Path $env:TEMP ("freightiq-research-" + [guid]::NewGuid().ToString("N"))
python -B -m FreightForcasting.simulated_live.automation.run_daily --once
python -B -m FreightForcasting.automation.main --status
python -B -m FreightForcasting.simulated_live.automation.run_daily --status
python -B -m FreightForcasting.simulated_live.automation.run_daily --as-of 2026-12-06 --workspace $trial
python -B -m FreightForcasting.simulated_live.automation.scheduler
python -B -m FreightForcasting.simulated_live.database.sync_worker --status --workspace $ledger
python -B -m FreightForcasting.simulated_live.database.sync_scheduler --enable --workspace $ledger
```

The `--as-of` mode requires a dedicated workspace outside the repository. The
scheduler commands are foreground processes; do not start one as part of a
test or documentation check. The database sync scheduler is optional and
distinct from the publisher.

For a deterministic generator trial, direct output to a new temporary
directory rather than the checked-in release or the default research ledger:

```powershell
$simTrial = Join-Path $env:TEMP ("freightiq-generator-" + [guid]::NewGuid().ToString("N"))
python -B -m FreightForcasting.simulated_live.generate_extension `
  --config FreightForcasting/simulated_live/specs/v2/simulation_config.json `
  --boundary FreightForcasting/simulated_live/specs/v2/boundary_manifest.json `
  --output-dir $simTrial --through 2026-01-14
```

Run existing offline regression suites with:

```powershell
python -B -m unittest discover -s FreightForcasting\simulated_live\tests -v
python -B -m unittest discover -s FreightForcasting\simulated_live\automation\tests -v
python -B -m unittest discover -s FreightForcasting\simulated_live\database\tests -v
python -B -m unittest discover -s tests\sprint3 -v
```

Database-backed tests additionally require the approved disposable database
and test-cluster identity settings.

## Recommended code-reading order

1. This guide and [the notebook guide](notebooks/README.md).
2. `automation/config.py`, then `main.py` and
   `scheduler.py`.
3. `automation/pipeline.py`, followed by `observations.py` and
   `storage.py`.
4. `simulated_live/synthetic_provider.py`, `historical.py`,
   `validate_extension.py`, then `simulated_live/inference.py` and
   `freight_features.py`.
5. `database/ledger_reader.py`, `sync_worker.py`, `forecast_sync.py` and
   `forecast_projection.py`.

This order follows a run from its entry point to generated observations,
point-in-time predictions, immutable storage and optional downstream reads.
