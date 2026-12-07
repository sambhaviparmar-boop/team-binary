# Sprint 3 dataset integration

**PASS for development-only processing and inspection. BLOCKED for operational use.** The two raw snapshots are preserved under [Sprint3 raw data](../../Data%20Collection/02_Raw_Data/Sprint3/). No Sprint 4 changes, model training, scenario changes or verified-database writes were made.

| Stage | Vessels | Demurrage |
|---|---|---|
| Received | 68,337 rows × 91 columns | 2,500 rows × 7 columns |
| Structural validation | 68,337 unique IMO values; no exact duplicates; 11,901 selected dry-bulk rows | 2,500 unique demurrage IDs and voyage IDs; no exact duplicates, missing values, or zero-duration/zero-cost inconsistencies |
| Cleaned | 11,727 screened records; 174 quarantined; 56,436 other ship types excluded | 2,500 accepted; no rejected rows |
| Derived research | DWT bands only; 2,530 screened records with positive reported DWT, length, beam and draft | 1,823 implied positive-duration rates; 677 null rates; 36 high IQR outliers retained |
| Source-verified / operationally approved | None | None |

The [source manifest](source_manifest.json) records bytes, SHA-256 and provenance limitations. The [machine-readable audit](DATASET_VALIDATION_RESULTS.json) includes all-column profiles, per-class and per-charter summaries and rejection counts. See the [vessel analysis](VESSEL_DATASET_ANALYSIS.md), [demurrage analysis](DEMURRAGE_DATASET_ANALYSIS.md), and [regression results](POST_DATASET_REGRESSION_REPORT.md).

## Reproduce from the repository root

```sh
.venv/bin/python 'Data Collection/08_Code_and_Handover/scripts/process_vessel_data.py'
.venv/bin/python 'Data Collection/08_Code_and_Handover/scripts/process_demurrage_data.py'
.venv/bin/python 'Data Collection/06_Validation/scripts/validate_sprint3_datasets.py'
.venv/bin/python -m validation.sprint3.vessel_dataset_demo
.venv/bin/python -m validation.sprint3.demurrage_dataset_demo --demurrage-id DEM-0000000002
```

The processors and combined validator accept `--input-dir`, `--output-dir` and `--rules`. Both demos accept `--input-dir` for generated outputs. CSV outputs and individual validation JSON files are in [processed Sprint 3 data](../../Data%20Collection/03_Processed_Data/Sprint3/). Quarantine CSVs preserve source columns and rejection reasons.

`ResearchDatasetLoader(directory, mode=ValidationMode.DEVELOPMENT)` explicitly loads screened vessel rows and positive-duration rate rows, preserving status and source labels. Operational mode rejects both methods before reading. The rows are not solver domain objects, and neither the TOML reference loader nor solver defaults use them. Existing mandatory input and source checks remain in place.

## Database disposition

Migration 004 describes effective-dated vessel specs and cost parameters with canonical source foreign keys. Partial research vessel rows cannot provide verified LOA, load-condition draft, effective dates or usable cargo capacity; the demurrage rows are observations, not effective-dated contractual tariffs. Neither belongs in those parameter tables. No voyage FK was invented.

The standalone [staging proposal](../../Data%20Collection/04_Database/sql/research_staging_proposal.sql) stores source manifests and original row payloads by snapshot SHA-256 and source ordinal, in a separate schema. The FK rejects orphans and the primary key rejects duplicate snapshot/row pairs. A disposable, network-disabled TimescaleDB 2.31.0 instance with tmpfs storage loaded 68,337 vessel and 2,500 demurrage rows. Repeating ingestion added zero rows; count, orphan and duplicate checks passed. The verified database remained read-only and does not have these relations. Migration 004 itself was not applied or exercised in this extension.

For a separately approved deployment, first verify the target, permissions, backup/rollback plan and manifest. The commands below intentionally name a **disposable** database target. Do not aim them at the verified database without explicit approval.

```sh
psql "$DISPOSABLE_RESEARCH_DATABASE_URL" -X -v ON_ERROR_STOP=1 \
  -f 'Data Collection/04_Database/sql/research_staging_proposal.sql'
.venv/bin/python 'Data Collection/08_Code_and_Handover/scripts/export_sprint3_staging_sql.py' \
  > /tmp/freightiq-sprint3-staging.sql
psql "$DISPOSABLE_RESEARCH_DATABASE_URL" -X -v ON_ERROR_STOP=1 \
  -f /tmp/freightiq-sprint3-staging.sql
```

## Outstanding closure

Obtain source/license/date/unit documentation and authenticated vessel particulars; obtain voyage, laytime, charter and rate evidence; source current berth/draft/tide and transfer requirements, including Dhamra; obtain **lighterage tariffs** (neither file contains them); approve congestion distributions and dependence policy; and run formal acceptance only after those inputs are available. The staging proposal is tested, not approved for persistence in the verified system.
