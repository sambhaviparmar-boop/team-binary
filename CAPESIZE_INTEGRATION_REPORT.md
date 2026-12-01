# FreightIQ Capesize integration

Capesize extends the freight benchmark from eight to twelve daily scenarios ahead of vessel comparisons planned for Sprint 3. Paradip and Visakhapatnam each have synthetic thermal and coking coal series. The 7,304 generated records are kept in a separate research CSV. The original 14,608 records retain their original values across the CSV and database.

## Sprint 1

| Vessel class | Before | After |
|---|---:|---:|
| Handymax | 1,826 | 1,826 |
| Supramax | 5,478 | 5,478 |
| Panamax | 7,304 | 7,304 |
| Capesize | 0 | 7,304 |
| Total | 14,608 | 21,912 |

The migration used one PostgreSQL transaction to register the synthetic source, resolve lanes and distances, stage the CSV with COPY, reject conflicting IDs or scenario dates, append missing rows and check coverage before commit. The historical fingerprint includes all original observation columns, including import timestamps. It was identical before and after the migration and matched the successful isolated restore.

| Research lane | Local lane ID | Distance proxy (NM) |
|---|---:|---:|
| HAY-PAR-THERMAL-CAPE | 2 | 4,885 |
| HAY-PAR-COKING-CAPE | 4 | 4,885 |
| HAY-VIZ-THERMAL-CAPE | 14629 | 4,989 |
| HAY-VIZ-COKING-CAPE | 14630 | 4,989 |

The local synthetic source is ID 14. A database allocates IDs for the new lanes and source. The 4,989 NM mapping was copied from the same existing port pair as a derived proxy. The Capesize JSON is the route manifest for these forecasting scenarios. The original route seed CSV remains the Sprint 1 seed configuration. Forecasting route codes remain AUS-HYD-PRD and AUS-HYD-VIZ, with the commodity and vessel fields identifying scenario series. Published berth specifications are unchanged. [Scenario assumptions and generation](Data%20Collection/08_Code_and_Handover/scripts/capesize/README.md)

The original CSV SHA-256 is `caf50a54b6dcdd7c7a032fb9b86c3c0385dcdc97dd81d5e7b41354e4d9b2ed9c`. The original database observation fingerprint is `8e1d80fc6ffca3222d53bedb0b1f97e3`. The isolated database appended 7,304 records, then zero on repeat, and rejected an injected conflict with no persistent changes. The approved live migration appended 7,304 records, then zero on repeat. Validation found 21,912 records, 12 scenarios, and zero freight source or lane orphans.

## Sprint 2 evaluation

The pooled LightGBM quantile bundle uses the original ordered 30 features and fits one model per quantile across both 30- and 60-day horizons. The model uses lagged freight and proxy observations through the day before each origin. Categorical levels are fitted from 2021–2023 training only. Both origin and target stay inside their assigned window. January–June 2024 selects boosting iterations and July–December 2024 calibrates per-horizon intervals. The 2025 data was held out from those stages and is now a previously inspected test set. Targets that cross windows and the initial 30-day feature warmup are excluded.

| 2025 test slice | 30-day MAPE | 30-day coverage | 60-day MAPE | 60-day coverage |
|---|---:|---:|---:|---:|
| Expanded model, all scenarios | 5.58% | 80.35% | 6.70% | 84.02% |
| Expanded model, original scenarios | 5.01% | 87.76% | 5.79% | 91.31% |
| Expanded model, Capesize | 6.71% | 65.52% | 8.53% | 69.43% |
| Lag-1 persistence, all scenarios | 6.59% | 78.91% | 7.70% | 81.34% |
| Lag-1 persistence, Capesize | 7.39% | 76.72% | 9.57% | 77.54% |
| Previous Sprint 2 bundle, original scenarios | 5.51% | 89.14% | 6.11% | 97.34% |

Lag-1 persistence uses the same last available rate as the model and derives its interval from July–December 2024 residuals. The previous bundle was evaluated on the matched original 2025 rows using its saved calibration. The pooled 30-day result meets the synthetic benchmark target of below 8% MAPE and approximately 80% coverage. Capesize alone misses the coverage target at both horizons and has lower coverage than its persistence baseline. Serial dependence and pooling limit the interpretation of nominal calibration. The generated data and synthetic proxies cannot establish commercial forecasting accuracy or physical vessel eligibility.

The metrics ledger includes pinball loss at each quantile, MAE, RMSE, MAPE, raw and served interval coverage, interval width, and raw and served quantile crossing by source, vessel class, route, commodity and scenario. The old model and forecast artifacts remain available. [Metrics](FreightForcasting/data/processed/capesize_evaluation/metrics.csv) · [Training manifest](FreightForcasting/data/processed/capesize_evaluation/training_manifest.json) · [Historical predictions](FreightForcasting/data/processed/capesize_evaluation/historical_inference.csv)

## Capesize interval recalibration

The evaluation above is the pooled calibration reference. The updated inference pipeline applies a separate Capesize adjustment at each horizon. The pooled offsets of −0.960 and −0.717 USD/DMT shrank both ends of the raw bands. In July–December 2024, pooled Capesize coverage was 57.95% and 63.31%, with all misses below Q10. The corresponding raw lower-tail miss rates were 16.7% and 21.4%, so pooled shrinkage amplified an existing lower-tail bias. The pooled original eight scenarios had 91.64% and 88.51% coverage in that calibration window.

The fit uses the finite-sample 90th-percentile order statistic of each signed tail score, with a nominal 10% error budget per tail. The 30-day fit used 616 rows across 154 origins, and the 60-day fit used 496 rows across 124 origins. Both cover the four Capesize scenarios. Both origin and target dates fall in July–December 2024. The fitted lower offsets were +0.426 and +0.762 USD/DMT relative to raw Q10. With zero 2024 upper misses, the unconstrained upper offsets would have cut more than 8 USD/DMT from raw Q90. The rule prevents contraction below the existing pooled upper bounds as a conservative choice for these serially dependent synthetic series. Other vessel classes retain their pooled offsets. The checksum-bound JSON sits beside the original model bundle. [Conformalized Quantile Regression](https://proceedings.neurips.cc/paper_files/paper/2019/hash/5103c3584b063c431bd1268e9b5e76fb-Abstract.html)

| Vessel class | Horizon | 2025 coverage, pooled → updated | Mean width, pooled → updated (USD/DMT) |
|---|---:|---:|---:|
| Capesize | 30 | 65.52% → 94.63% | 10.54 → 11.90 |
| Capesize | 60 | 69.43% → 92.13% | 11.11 → 12.59 |
| Handymax | 30 | 95.52% | 6.29 |
| Handymax | 60 | 93.44% | 6.63 |
| Panamax | 30 | 84.55% | 8.18 |
| Panamax | 60 | 90.49% | 8.67 |
| Supramax | 30 | 89.45% | 6.99 |
| Supramax | 60 | 91.69% | 7.38 |

Capesize Q10 pinball loss improved from 0.3695 to 0.2571 at 30 days and from 0.4066 to 0.3024 at 60 days. Q50/Q90 pinball losses were identical. Q50 MAPE stayed at 6.71% and 8.53%, respectively. Served intervals had zero crossings, and all original-scenario predictions were identical. The updated intervals are wider and exceed the 80% target. The 2025 dataset was previously inspected, and its labels were used only for this retrospective evaluation of the frozen adjustments. Serial dependence and the limited number of scenarios preclude treating these coverage rates as a guarantee. [Per-vessel and pooled metrics](FreightForcasting/data/processed/capesize_evaluation/interval_calibration_metrics.csv) · [Calibration artifact](FreightForcasting/data/processed/models/quantile_models_capesize.interval_calibration.json)

The default inference loader discovers the matching sidecar automatically. Pass `use_vessel_calibration=False` to reproduce the pooled results. To evaluate the frozen calibration into a fresh temporary file:

```powershell
$intervalMetrics = Join-Path $env:TEMP ("freightiq-interval-" + [guid]::NewGuid().ToString("N") + ".csv")
python -m FreightForcasting.calibrate_capesize evaluate --output "$intervalMetrics"
```

The original fit can be reproduced with `python -m FreightForcasting.calibrate_capesize fit --model <fresh-copy-of-bundle>`. Copy only the frozen model into a temporary directory first. The command writes the adjacent JSON from the July–December 2024 window and fails if the destination exists.

## Reproduction

Run from the repository root using the project's Python dependencies and the root database configuration. The following commands verify the existing snapshot and live database. To reproduce the figures, pass the temporary snapshot directory to the checkout validator using `--directory` and add `--report`.

```powershell
python "Data Collection/08_Code_and_Handover/scripts/capesize/validate_capesize_data.py"
python "Data Collection/06_Validation/scripts/validate_db.py" --expect-capesize --read-only
python -m FreightForcasting.verify_capesize
```

For a byte-for-byte training replay from the checksummed CSVs, use the training manifest versions and fresh destinations. The audit used NumPy 2.4.0 as recorded in that manifest, while the general requirements pin 2.4.1. A database replay uses the same settings with `--input database` and requires a migrated development database.

```powershell
$replay = Join-Path $env:TEMP ("freightiq-training-" + [guid]::NewGuid().ToString("N"))
python -m FreightForcasting.train_capesize --input research --model "$replay/bundle.joblib" --evidence "$replay/evaluation"
```

For an authorized migration, first restore and verify the original database in isolation, then pass the target database name and verified original fingerprint. The example fingerprint is for the original 14,608 observations on this checkout. The generator's existing snapshot and separate-output replay steps are in the dataset README. [Dataset generation instructions](Data%20Collection/08_Code_and_Handover/scripts/capesize/README.md)

```powershell
python "Data Collection/08_Code_and_Handover/scripts/ingest_capesize.py" --apply --expected-database freightiq --expected-baseline 8e1d80fc6ffca3222d53bedb0b1f97e3
```

For historical database inference:

```python
from FreightForcasting.forecast_inference import CAPESIZE_MODEL_PATH, ForecastInference
from FreightForcasting.freight_data import load_freight_observations

history = load_freight_observations(require_capesize=True)
forecast = ForecastInference(CAPESIZE_MODEL_PATH).predict_history(history, "2025-09-01")
print(forecast.loc[forecast["vessel_class"].eq("Capesize")])
```

All four Capesize series were exercised at both horizons. The historical target dates are October 1 and October 31, 2025. The saved expanded model also ran on the original eight scenarios. The original bundle retains its original 1–60 day interface.

## Final audit and known limitations

- The December 1, 2026 read-only audit verified 21,912 observations, 1,826 unique daily dates in each of the 12 scenarios, eight validated foreign-key constraints, the original database fingerprint, and exact parity for all 7,304 resolved Capesize rows. The prior isolated and live tests demonstrated zero-row replay and conflict rollback. The audit did not run the write-capable importer.
- The dataset, generator and config matched their manifest checksums. The generation reproducibility evidence is the earlier byte-identical repeat. The audit replayed training into temporary paths with the frozen settings, verified the bundle, original metrics and historical predictions byte for byte, and reproduced the frozen interval metrics without fitting the sidecar. Point-in-time inference passed on the live database for 24 expanded historical forecasts and 480 legacy forecasts. The full retrospective evaluation matched pre- and post-calibration outputs exactly for the original eight scenarios.
- The Capesize intervals overcover the nominal 80% target on the previously inspected 2025 synthetic test set. Coverage is 94.63% at 30 days and 92.13% at 60 days, with widths of 11.90 and 12.59 USD/DMT. These figures are retrospective and do not provide an independent estimate of future calibration. Official observed Baltic index records remain unavailable in the local database.
- Real-world freight accuracy requires verified market data and independent evaluation. Vessel eligibility requires vessel-specific draft and hydrostatics, berth and terminal acceptance, tidal windows, and under-keel clearance. The four Capesize lanes remain research scenarios.

## Rollback

Any validation failure before commit aborts the append transaction. For a post-commit rollback, preserve a fresh dump of the current database and freeze writers first. Restore the retained pre-Capesize archive to an isolated TimescaleDB database using the sequence below. Check the original fingerprint, 14,608 freight rows and ten trade lanes before switching development configuration to the restored database. Check for work performed after the migration before an approved production-style switch. A targeted rollback of a shared database requires reviewing downstream references and removing only the Capesize source's appended observations, its run provenance, the two newly allocated Vizag lanes and their copied distances in one authorized transaction. Preserve the pre-existing Paradip lanes and any subsequent unrelated data.

With a running isolated container and a fresh target database, set the container and database variables to those names:

```powershell
$restoreContainer = "freightiq-restore-new"
$restoreDatabase = "freightiq_restore"
$backup = "C:/Users/DELL/FreightIQ_Backups/freightiq_before_capesize.dump"
docker cp "$backup" "${restoreContainer}:/tmp/freightiq_before_capesize.dump"
docker exec "$restoreContainer" psql -X -v ON_ERROR_STOP=1 -U freightiq -d "$restoreDatabase" -c "CREATE EXTENSION IF NOT EXISTS timescaledb" -c "SELECT timescaledb_pre_restore()"
docker exec "$restoreContainer" pg_restore --exit-on-error --no-owner --no-privileges -U freightiq -d "$restoreDatabase" /tmp/freightiq_before_capesize.dump
docker exec "$restoreContainer" psql -X -v ON_ERROR_STOP=1 -U freightiq -d "$restoreDatabase" -c "SELECT timescaledb_post_restore()"
```

The original archive is retained at `C:\Users\DELL\FreightIQ_Backups\freightiq_before_capesize.dump`. [Execution log](CAPESIZE_PROGRESS.md)
