# FreightIQ Sprint 1 handover

## Package contents

- `scripts/` contains the active project configuration helper,
  ingestion scripts, and weekly index SQL/export assets.
- The database schema, seed scripts, Compose configuration, validation scripts,
  SQL checks, and existing index validation output are in their numbered
  package folders.
- The [source inventory](../02_Data_Sources/README.md) lists bundled inputs, processed files, and unavailable originals.
- The local configuration is kept only in the repository-root `.env`;
  passwords and the database connection string are intentionally excluded
  from this handover package. Git ignores `.env*` files.

## Prerequisites and setup

1. Windows PowerShell, Docker Desktop with Compose v2, and Python 3.13.
2. Create the root `.env` using the [Sprint 1 settings](../README.md) and
   install the dependencies from the project root.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

3. Start/check the local service:

   ```powershell
   docker compose --env-file .env -f "Data Collection/04_Database/docker-compose.yml" up -d
   docker compose --env-file .env -f "Data Collection/04_Database/docker-compose.yml" ps
   ```

4. On an empty database volume, Compose initializes the base schema. An
   existing volume is not recreated or migrated. Never use `docker compose
   down -v` or drop tables to prepare this submission.

The [Sprint 1 README](../README.md) is the active project guide. Database setup details and the safe new-database recreation
procedure are in [`04_Database/README.md`](../04_Database/README.md).

## Execution order for a fresh local development database

Run from the repository root:

1. Confirm a fresh/empty local development volume and bring up Compose.
2. `python "Data Collection/08_Code_and_Handover/scripts/ingest_route_config.py" --input "Data Collection/05_Port_and_TradeLane/route_configuration.csv"`
3. `python "Data Collection/08_Code_and_Handover/scripts/ingest_freight_csv.py" --input "Data Collection/08_Code_and_Handover/scripts/FreightIQ_Freight_Forecasting_2021_2025_Calibrated.csv"`
4. `python "Data Collection/08_Code_and_Handover/scripts/ingest_brent_market.py"`
5. `python "Data Collection/08_Code_and_Handover/scripts/ingest_coal_trade_volumes.py"`
6. Review optional research seed/migration scripts before use. They are not
   necessary to recreate the recorded ingestion run and do not verify source
   values.
7. Run validation only when intentional: `python "Data Collection/06_Validation/scripts/validate_db.py"`
   appends check results to `validation_results`. It is not a read-only
   diagnostic.

The explicit route and freight input paths are relative to the repository root. Brent and coal importers check `Data Collection/data/` first and then the
bundled CSVs alongside the scripts. The bundled Brent/coal CSVs are exported or
cleaned formats, which the importers recognize separately from the original
raw inputs.

The weekly index transformation can be generated with
`python "Data Collection/08_Code_and_Handover/scripts/export_weekly_indices.py"` when the three daily index source
files exist under `Data Collection/data/indices/`. If they are absent, the script validates and
reuses the packaged weekly file in `03_Processed_Data/`. Its SQL loader
requires staging the CSV at the path expected by `\copy`, and inserts
**derived, unverified** community data. Do not use this dataset to satisfy the
approved-observed index check.

Do not replay setup or ingestion against the existing project database just
to reproduce evidence. Idempotent import behavior does not make all other
commands read-only.

## Environment template

Create the repository-root `.env` using the settings documented in the [Sprint 1 README](../README.md). Replace sample values locally; do not commit or submit the
populated `.env`.

## Troubleshooting

- **`DATABASE_URL is not set`:** configure the repository-root `.env` or set
  the variable in the current PowerShell session.
- **Compose reports schema/table issues:** confirm whether the volume already
  existed. Compose init scripts are run for an empty database directory only;
  review migrations rather than deleting the volume.
- **Coal importer reports missing input:** it searches for
  `Data Collection/data/india_coal_imports_data.csv` and then the bundled
  `Data Collection/08_Code_and_Handover/scripts/india_coal_imports_data.csv`.
- **Index validator/exporter reports missing daily inputs:** place the
  original BDI/BCI/BPI source files under `Data Collection/data/indices/`. Without those daily
  files, validation uses the packaged weekly CSV and export reuses that
  existing weekly output.
- **Index source validation does not make rows observed:** community source
  rows remain derived/unverified; use independently verified and approved
  sources only for the blocked check.
- **Distances or berth records appear operational:** they are proxy/research
  references. Confirm independently with current port and navigational sources.

## Handover notes

- Project-level disposition and blockers are summarized in
  [`SPRINT1_ACCEPTANCE_REPORT.md`](../SPRINT1_ACCEPTANCE_REPORT.md).
- Existing recorded database counts: see the timestamped read-only snapshot
  and acceptance report.
- Known blockers: official verified BDI/BCI/BPI observations, coal-unit and
  export-provenance confirmation, independent route/berth verification, and
  original repeat-ingestion logs.
- The checkout includes the calibrated CSV and an archived reviewed CSV. Keep database dumps and credentials outside Git.
- See the [source inventory](../02_Data_Sources/README.md#license-and-handling-notes) for licensing status.

## Capesize forecasting snapshot

The Capesize generator exports a research CSV with unresolved database metadata. The dedicated `scripts/ingest_capesize.py` importer verifies the manifest, resolves lane and source metadata, and appends through the transaction checks. Run Sprint 1 database validation with `--expect-capesize --read-only` for the expanded profile. [Generator and feasibility assumptions](scripts/capesize/README.md) · [Integration report](../../CAPESIZE_INTEGRATION_REPORT.md)
