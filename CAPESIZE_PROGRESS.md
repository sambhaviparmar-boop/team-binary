# Capesize integration progress

Branch `feat/capesize-integration`

Completed December 1, 2026

## 1. Repository and generation

- `git status --short --branch` confirmed the existing feature branch and the untracked Capesize draft. A read-only Docker and SQL inspection confirmed ten trade lanes, two Paradip Capesize lane IDs and 14,608 original observations. The calibrated CSV SHA-256 was recorded before generation.
- Preserved the draft Python analysis as `analyze_existing_data.py`. Updated `capesize_config.json` and implemented `generate_capesize_data.py`. Generated `FreightIQ_Capesize_2021_2025_Synthetic.csv` and `generation_manifest.json`.
- `generate_capesize_data.py --generate` returned 7,304 rows. A fresh output directory produced the same SHA-256, `4ead6fba520f7e96129e8c36c022d1cfac2a6e5b7c786b3996404ccea18043d0`. The missing-flag and existing-output cases were rejected. The four requested rate anchors and 80% cargo utilization are research assumptions.

## 2. Dataset validation

- Added `validate_capesize_data.py`. Ran it with `--report` and generated `validation_report.md`, four CSV diagnostics and two plots. All structural checks passed. Visually inspected the plots.
- Rates ranged from 12.77 to 26.79 USD/DMT, and 22.1% exceeded their matched Panamax rate. The existing CSV retained its pinned checksum. No parameters changed after validation.
- The active Python environment had no Matplotlib installation. Installed the project's existing plotting dependencies in a temporary directory for reporting.

## 3. Database integration

- Added `ingest_capesize.py`, updated `ingest_freight_csv.py` to direct the research data to the dedicated importer, and added the expanded profile and read-only mode to `validate_db.py`.
- Restored the 3,430,357-byte retained archive into a separate TimescaleDB container with `timescaledb_pre_restore()`, `pg_restore --exit-on-error --no-owner --no-privileges`, and `timescaledb_post_restore()`. The 14,608 original observations and ten trade lanes restored successfully. A read-only live check matched the restored original observation fingerprint `8e1d80fc6ffca3222d53bedb0b1f97e3`.
- Ran `ingest_capesize.py --apply --expected-baseline …` in isolation twice. It returned 7,304 inserted, then zero. An injected conflicting staged row was rejected and five persistent table fingerprints matched after rollback. An early validator import error was corrected before verification.
- After explicit approval, ran `ingest_capesize.py --apply --expected-database freightiq --expected-baseline 8e1d80fc6ffca3222d53bedb0b1f97e3` on live local PostgreSQL twice. It returned 7,304 inserted, then zero. Source ID 14 and Vizag lane IDs 14629 and 14630 were resolved. Paradip IDs 2 and 4 were reused. The original observation fingerprint matched.
- `validate_db.py --expect-capesize --read-only` passed structural checks for 21,912 rows, 12 scenarios, 12 lanes, zero orphan source or lane IDs and 1,826 dates. The official observed-index check remains blocked because the database has zero approved observed Baltic index records. The backup and Git stash were retained.

## 4. Forecasting and verification

- Updated `freight_data.py`, `forecast_inference.py`, and the inspection, EDA, feature and training notebooks. Added `freight_features.py`, `train_capesize.py` and `verify_capesize.py`.
- `python -m FreightForcasting.train_capesize` ran against the isolated migrated database and saved the separate `quantile_models_capesize.joblib` bundle, segmented metrics, training manifest and historical predictions. Training used 2021–2023, early stopping used January–June 2024 and interval calibration used July–December 2024. Evaluation used 2025. The original model bundle was retained.
- `python -m FreightForcasting.train_capesize --input research --model <fresh-path> --evidence <fresh-path>` reproduced the metrics and historical predictions byte for byte. LightGBM 4.7.0 emitted a deprecation warning for the existing evaluation argument.
- `python -m FreightForcasting.verify_capesize` passed against the live database. It checked eight foreign-key constraints, source parity, independently joined targets, split boundaries, feature timing, 24 expanded historical predictions and 480 original-bundle predictions. Both horizons passed for all four Capesize scenarios.
- Executed all code cells in the dataset inspection, EDA, and feature engineering notebooks with the live read-only loader and an offscreen plotting backend. The final training notebook retains its original experiment and points to the executed 30/60-day CLI for Capesize.
- Added the integration report, updated repository and Sprint 1 documentation, and added the Capesize dataset README. The original pooled intervals undercovered the four Capesize scenarios. Section 5 records the subsequent calibration.

## 5. Capesize interval recalibration

- Added `calibrate_capesize.py`, a checksum-bound interval sidecar, and a separate comparison CSV. Updated inference, verification, and documentation. The frozen LightGBM artifacts and database records were preserved.
- Ran `python -m FreightForcasting.calibrate_capesize fit` on July–December 2024 score rows, then `python -m FreightForcasting.calibrate_capesize evaluate` on the previously inspected 2025 test set. Capesize coverage increased from 65.52% to 94.63% at 30 days and from 69.43% to 92.13% at 60 days. Width increased by 1.36 and 1.48 USD/DMT. Q50 and the original eight scenarios were identical.
- Removing all 2025 rows or multiplying their rates by ten reproduced the fitted sidecar exactly. A wrong model checksum was rejected. Live read-only `python -m FreightForcasting.verify_capesize` passed with zero served quantile crossings and verified all 24 expanded and 480 legacy historical predictions.

## 6. Final integration audit

- Ran the read-only Sprint 1 validator and `python -m FreightForcasting.verify_capesize`. Verified 1,826 daily rows per scenario, all eight relevant foreign-key constraints, the original observation fingerprint, and one successful Capesize import. A separate read-only comparison matched all 7,304 resolved rows, including payload, source and lane. Used the earlier append, repeat and rollback tests as migration execution evidence.
- Verified the canonical CSV, Capesize CSV, config and generator checksums against the manifest and previous deterministic replay. Replayed the frozen training configuration into a temporary directory and reproduced the model, metrics and historical predictions byte for byte. Re-evaluated the existing calibration sidecar and reproduced its metrics byte for byte. The dataset and calibration were not regenerated during closure.
- Reviewed tracked diffs and all untracked milestone files. The largest new file is the 6.47 MB research CSV, followed by the 0.45 MB model. Both support reproducibility. Keep the untracked `.vscode/settings.json` and ignored `.env` and Python caches out of the milestone commits. The credential scan found only the existing README placeholders. Reproduction outputs went to the system temporary directory. Added Git attributes to preserve checksum-sensitive files across checkouts and corrected stale reproduction instructions.
- Capesize coverage exceeds the nominal target, the 2025 synthetic test set was previously inspected, and the benchmark cannot establish commercial accuracy or operational vessel eligibility. These remain milestone limitations. The database, existing model artifacts, backup and stash were preserved.

### Local commit plan

1. `feat(data): add reproducible Capesize snapshot and append ingestion` groups the dataset, generation and validation evidence, ingestion scripts, DB validator and checksum attributes.
2. `feat(forecast): integrate Capesize models and vessel interval calibration` groups the loader, feature pipeline, notebook updates, training and inference, calibration, verifier, frozen bundle and evaluation artifacts.
3. `docs: record Capesize integration audit and limitations` groups the root, database and handover README changes and the two milestone reports. The dataset README travels with the data commit.

Run these from the feature branch. Inspect the staged set before each commit.

```powershell
git status --short --branch
git diff --check

git add -- .gitattributes "Data Collection/08_Code_and_Handover/scripts/capesize" "Data Collection/08_Code_and_Handover/scripts/ingest_capesize.py" "Data Collection/08_Code_and_Handover/scripts/ingest_freight_csv.py" "Data Collection/06_Validation/scripts/validate_db.py"
git diff --cached --check
git diff --cached --stat
git commit -m "feat(data): add reproducible Capesize snapshot and append ingestion"

git add -- FreightForcasting/freight_data.py FreightForcasting/freight_features.py FreightForcasting/train_capesize.py FreightForcasting/forecast_inference.py FreightForcasting/calibrate_capesize.py FreightForcasting/verify_capesize.py FreightForcasting/data/processed/capesize_evaluation FreightForcasting/data/processed/models/quantile_models_capesize.joblib FreightForcasting/data/processed/models/quantile_models_capesize.interval_calibration.json "FreightForcasting/01_dataset_inspection (1).ipynb" FreightForcasting/02_EDA.ipynb FreightForcasting/03_FeatureEngineering.ipynb FreightForcasting/FinalModelTraining.ipynb
git diff --cached --check
git diff --cached --stat
git commit -m "feat(forecast): integrate Capesize models and vessel interval calibration"

git add -- README.md "Data Collection/04_Database/README.md" "Data Collection/08_Code_and_Handover/README.md" CAPESIZE_INTEGRATION_REPORT.md CAPESIZE_PROGRESS.md
git diff --cached --check
git diff --cached --stat
git commit -m "docs: record Capesize integration audit and limitations"
git status --short --branch
```

The audit left the milestone files unstaged.

[Integration report](CAPESIZE_INTEGRATION_REPORT.md)
