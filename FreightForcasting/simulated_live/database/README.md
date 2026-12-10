# Research database schema

`research_001_ledger.sql` defines the three independent research tables. Phase 4B's published filesystem ledger remains the source of truth. This package contains the schema, isolated synchronization CLI, and integration tests. Forecast storage is pending. Sprint 3 retains `004_sprint3_optimization.sql`.

## Tables

| Relation | Purpose and constraints |
|---|---|
| `research.ingestion_runs` | One UUID per attempt. Records ledger ID, batch kind, source SHA-256, optional observation revision and coverage, execution timestamps, status, counts, error metadata, and source manifest JSON. A partial unique index allows one successful import per ledger, batch kind, and digest while permitting separate failed attempts. |
| `research.synthetic_freight_observations` | One deterministic V2 record ID and one row per scenario and date. Stores route and scenario keys, ports, freight rate, distance, BDI/BPI proxies, units, synthetic labels, extreme flag, source and assumptions, generator provenance, row digest and raw JSON. An indexed foreign key points to the ingestion attempt. The database timestamp records the import. Unrestricted `numeric` preserves the source decimal scale without rounding, and checks reject nonpositive and nonfinite values. Empty historical source IDs, lane IDs, and import timestamps from the ledger CSV have no database equivalents here. |
| `research.pipeline_execution_logs` | One original Phase 4B run UUID. Stores retry lineage, trigger, run and validation statuses, scheduled/start/completion times, assessment cutoff and forecast origin, row counts, model and generator versions, simulation flag, research-only status, original JSON, payload SHA-256, and database ingestion time. PostgreSQL `timestamptz` preserves each instant and the JSON preserves its original offset string. The log can reference an unavailable earlier retry via its original UUID. |

An interrupted execution is represented by the source status `running` and a null completion time. A later retry has its own UUID. `execution_kind` is present on published forecast events inside the original log payload when available. There is no run-level execution-kind column.

## Migration and access

Run the entire SQL file inside one transaction. It takes a transaction-scoped advisory lock, builds a candidate definition, and publishes it as `research` on first application. An exact replay preserves table identities, rows, and grants. It compares relations, columns, defaults, constraints, indexes, and user triggers. A conflicting definition aborts the transaction. The candidate namespace is reserved to this migration and disappears on commit or rollback.

The migration revokes public access to the schema and all its tables. Runtime roles should be separately provisioned, without membership in the schema owner or another broad database role. Grant `USAGE` on `research` to approved research roles. A sync role needs `SELECT, INSERT` on the three specific tables. A research provider needs `SELECT` only on the observation table and separately approved historical sources. Operational roles receive no research grants. The test suite proves these boundaries with disposable roles.

SQL enforces type, calendar, identity, uniqueness, reference, unit, provenance and checksum-format constraints. Phase 4D.3 must verify canonical digests against the source artifacts, ledger manifests, committed prefix, original execution metadata, the pinned scenario registry, complete 12-row days and a single shared BDI/BPI pair. It must compare an existing key's canonical content on replay and fail on a conflict. The tests exercise those insert boundaries with fixtures inside isolated transactions. They do not implement an importer.

## Isolated verification

Use a separate TimescaleDB instance on a dedicated volume with a local loopback port such as `55432`. Initialize the test database as `freightiq_research_test`, with the TimescaleDB extension available. Use the credentials of that test cluster's owner. Obtain `FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID` by querying `pg_control_system()` directly inside the test container. Provide `FREIGHTIQ_RESEARCH_TEST_URL` through the test process environment. Keep the repository's existing `DATABASE_URL` pointed at the canonical endpoint for the before-and-after read-only audit.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B -m unittest discover -s FreightForcasting/simulated_live/database/tests -v
```

The suite requires both explicit test settings, rejects canonical ports, and verifies the target cluster ID and database before enabling writes. It checks historical fingerprints in read-only transactions before and after testing. Row, role and schema-drift fixtures roll back. No test writes to the rolling workspace.

## Manual synchronization in the isolated database

After an owner has applied `research_001_ledger.sql` in the disposable instance, use a separate login with `USAGE` on `research`, `SELECT, INSERT` on its three tables, and `EXECUTE` on `pg_catalog.pg_control_system()` for the identity check. The sync rejects database owners, privileged roles, schema creators, and roles with update, delete, or truncate access to the research tables.

Supply these variables through the command process environment:

- `FREIGHTIQ_RESEARCH_SYNC_URL` is the append-only role's explicit loopback DSN for `freightiq_research_test` on the isolated port. Keep credentials private.
- `FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID` is the system identifier obtained inside the isolated container.
- `FREIGHTIQ_CANONICAL_SYSTEM_ID` is the separate cluster identifier from the canonical read-only verification. The sync does not connect to the canonical database or use `DATABASE_URL`.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B -m FreightForcasting.simulated_live.database.sync --dry-run
& $py -B -m FreightForcasting.simulated_live.database.sync --once
& $py -B -m FreightForcasting.simulated_live.database.sync --status
```

`--dry-run` and `--status` use read-only transactions and report missing and matched rows, conflicting keys, and dates behind the verified publication. `--once` imports a verified snapshot of the current rolling ledger. It compares the pointer, execution records, and forecast manifest inventory around filesystem validation, and retries if a concurrent publication changes that view.

The write transaction takes an advisory lock, checks persisted values and digests, records the observation ingestion before inserting linked observations, then inserts eligible execution logs and verifies the projection before commit. A semantic or database error rolls back the import; failed attempt records are written separately where the target remains reachable. On a lost connection it reconnects once and compares the exact same snapshot with committed rows and audit identities. Repeating a successful batch adds no rows or duplicate success audit.

Finalized execution records are eligible for import. A record still marked `running` is imported only when a finalized retry provides evidence it was interrupted. Forecast seals and exports are inspected to verify execution links. No forecast values are stored in PostgreSQL. The filesystem ledger remains authoritative, and the CLI has no scheduler hook. Migration `004` remains reserved for Sprint 3.

## Isolated observation inference

`DatabaseObservationProvider` implements the existing Phase 4A interface. Configure `FREIGHTIQ_RESEARCH_PROVIDER_URL` with an explicit isolated endpoint and a dedicated read-only role. Use the same separate test and canonical cluster identifiers documented above. The role needs `EXECUTE` on `pg_catalog.pg_control_system()`, and `USAGE` and `SELECT` for the historical freight/source relations and the research observation relation. Use the sync login separately.

For an isolated parity fixture, synchronize the verified V2 ledger first. Then restore the historical source tables into that test database. This order preserves the Phase 4D.3 sync guard against targets containing the canonical freight table. The provider reads the two allowlisted synthetic historical sources through 31 December 2025 and V2 research from 1 January 2026. Both parts of a boundary window use one repeatable-read, read-only transaction. Requests require exactly 30 contiguous dates and 12 scenarios per date.

Run the provider and inference suites together against a fresh disposable cluster. The tests restore historical fixtures only after verifying the isolated identity. `FREIGHTIQ_RESEARCH_TEST_URL` is the disposable owner DSN used for fixture setup. The suite provisions separate sync and provider roles and reads the canonical database only for an authenticated historical export and before-and-after checks. Run the existing schema/sync regression suite on a separate fresh instance.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B -c "import sys,unittest; sys.path.insert(0,'FreightForcasting/simulated_live/database/tests'); suite=unittest.defaultTestLoader.loadTestsFromNames(['test_provider','test_inference_parity']); sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())"
```

Database-backed inference is offline. Research forecasts keep `RESEARCH_ONLY_UNAPPROVED_SIMULATION`. The observation provider leaves the CSV scheduler, optimizer, and operational admission policy in place.

## Sealed forecast archive

Apply `research_002_forecasts.sql` as owner, in one transaction, after `research_001_ledger.sql` on a disposable target. Replay `research_002` to check its definitions. The strict `research_001` schema comparator expects only its original objects, so a later deployment should record the ordered migration versions and avoid replaying `research_001` over the expanded schema. Migration `004` remains separate.

`research.freight_forecasts` stores one row per source forecast ID and one authoritative publication per scenario, origin, and horizon. The published row payload, its SHA-256, and its ordinal are retained. Unrestricted `numeric` stores the exact published decimal values. `research.forecast_archive_runs` holds a distinct audit attempt per origin and the source manifest, seal, CSV and JSON digests. A successful attempt links exactly one complete 24-row batch. Failed import attempts can be recorded separately after rollback. The earlier ingestion audit enum remains scoped to observations and execution logs. No second physical forecast distribution is created.

Before archiving, the existing Phase 4D.3 sync must mirror the original and availability execution records. The archive verifies their content and digests. The source publisher seals the original outputs before writing a finalized execution record. Because the seal has no exact commit timestamp, the projection uses the earliest verified publishing or recovery run's completion as a **conservative availability bound**. It preserves the original scheduled and generated times in both typed columns and the archived payload. Generation time alone does not establish availability. Pinned generator configuration and boundary digests come from the verified observation ledger. The input snapshot digest is recomputed from the 30 prior observation dates without invoking a model. The seal does not contain a separate feature-matrix digest, raw interval endpoints, source IDs, or lane IDs.

Configure `FREIGHTIQ_FORECAST_SYNC_URL` for an isolated append-only login. It needs `USAGE` on `research`, `EXECUTE` on `pg_catalog.pg_control_system()`, `SELECT, INSERT` on the two archive tables, and `SELECT` on `research.pipeline_execution_logs`. Supply the two cluster identifiers documented above. Run manually:

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B -m FreightForcasting.simulated_live.database.forecast_sync --dry-run
& $py -B -m FreightForcasting.simulated_live.database.forecast_sync --once
& $py -B -m FreightForcasting.simulated_live.database.forecast_sync --status
```

Forecast sync verifies the source files before taking the database lock. It reads back typed rows, reconstructs the manifest and both exports, and checks their hashes before committing. Exact replay is a no-op. A conflict rolls back the attempted import. After a lost connection, retry checks the same sealed identities against committed content.

### Sprint 3 projection contract

Grant a separate login `USAGE` on `research`, `SELECT` on `research.sprint3_forecast_projection`, and `EXECUTE` on the cluster identity function. Use that login as `FREIGHTIQ_FORECAST_PROJECTION_URL`. The view limits columns and rows. The Python entry point enforces request-specific availability and admission:

```python
ForecastProjection.from_environment().select(
    scenario=("AUS-HYD-PRD", "Capesize", "thermal_coal"),
    origin=origin_date, horizon_days=30, planning_as_of=aware_timestamp,
)
```

The request must name the exact scenario key and a project-local planning date matching the origin. It returns one immutable mapping with exact `Decimal` calibrated quantiles, forecast and manifest IDs, cutoff and target dates, model/calibration/snapshot digests, schedule and generation times, `available_at` and its basis, and research provenance. A publication available only after its origin day cannot serve a same-day planning request. Operational mode, missing/stale or mixed publications, unsupported routes, and `require_raw=True` are rejected. `raw_endpoints_available` is false. Currency USD is derived from the USD/DMT unit. Invoke the Python contract for planning requests rather than querying the view as a substitute for availability checks.

Phase 4D.4C needs an approved calibrated input type or extension at Sprint 3's existing forecast seam. Its scenario generator currently requires the concrete `ForecastDistribution` with raw endpoints. Keep the historical inference adapter intact and pass the verified calibrated distribution into existing costing and scenario logic. Use the original forecast ID and manifest hash for run evidence. The view cannot satisfy the existing bigint foreign key to Sprint 3's `forecast_distributions`.
