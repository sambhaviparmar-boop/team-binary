# Integrated research database

The Compose service uses the separately provisioned `.env.research-docker` file and the named persistent volume `freightiq-integrated-research-data`. The port binds only to `127.0.0.1:55437`. Keep the ignored `.env.research*` files private and back up the volume and credentials through your normal local process. Do not use `docker compose down -v`: it removes the persistent volume.

## Initialize a new isolated instance

Use Docker Compose v2 and a fresh PowerShell window. Check that the container name, port 55437 and volume are unused. Stop if they already exist. These instructions are for a new approved instance only. Never target a historical database or another research archive. Copy [docker.env.example](docker.env.example) to the root as `.env.research-docker` without overwriting any existing file. Set a unique, strong administrator password privately. The container uses PostgreSQL 16 with TimescaleDB. Keep the db name `freightiq_research_test` required by the target guards.

```powershell
docker compose -f infra/research/compose.yaml up -d --wait
$container = 'freightiq-integrated-research'
$db = 'freightiq_research_test'
docker exec $container psql -X -U postgres -d $db -c "SELECT current_database(), system_identifier, to_regnamespace('research'), to_regclass('public.freight_observations') FROM pg_control_system()"
```

The final two fields must be null. Obtain the historical system identifier independently using `SELECT system_identifier FROM pg_control_system()` as an authorized administrator on the historical cluster. Confirm distinct identifiers and the intended new target before applying any SQL. Do not change historical grants. Apply 001 then 002 once on an empty instance. After 002, replaying 001 rejects the additional forecast relations. On restart use the existing volume and go straight to the checks below. Never reset a schema to bypass that guard.

```powershell
$sql = 'FreightForcasting/simulated_live/database/sql'
foreach ($file in 'research_001_ledger.sql','research_002_forecasts.sql') {
    Get-Content -Raw -Encoding UTF8 "$sql/$file" | docker exec -i $container psql -X -1 -f - -v ON_ERROR_STOP=1 -U postgres -d $db
    if ($LASTEXITCODE) { throw "Research migration failed" }
}
Get-Content -Raw infra/research/roles.sql | docker exec -i $container psql -X -v ON_ERROR_STOP=1 -U postgres -d $db
if ($LASTEXITCODE) { throw "Role setup failed" }
docker exec -it $container psql -X -U postgres -d $db
```

At the interactive psql prompt use each command below. Enter a different strong password at each prompt. Keep all secrets in private local storage.

```text
\password fiq_ledger
\password fiq_archive
\password fiq_worker
\password fiq_health
\password fiq_projection
\q
```

[roles.sql](roles.sql) grants append-only table access to the separate ledger, forecast archive and combined worker roles. Health reads five tables. The projection login reads only the Sprint 3 view. Each login can verify the cluster identity. No runtime login needs ownership or administrative rights.

Create root `.env.research` from [runtime.env.example](runtime.env.example) and root `.env.research-projection` from [projection.env.example](projection.env.example). Fill in the two independently checked numeric identifiers and URL-encoded role passwords. Preserve double quotes and use UTF-8 without BOM. Limit access to the files. Do not change the historical `DATABASE_URL`. Use a separate shell with no writer environment variables for Streamlit. The dashboard reads the projection file and the historical connection.

## Check and synchronize

Complete the [V2 setup](../../README.md#optional-rolling-research-and-synchronized-forecasts) first. Inspect the dry run. Stop on conflicts or unexpected origins. Only synchronize with explicit write authorization for this new instance. Run the sync twice to verify zero additional inserts.

```powershell
. .\infra\research\load-env.ps1
$ledger = (Resolve-Path 'FreightForcasting/data/simulated_live/ledger/rolling_research_v2').Path
.\.venv\Scripts\python -m FreightForcasting.simulated_live.database.sync_scheduler --check --workspace $ledger
.\.venv\Scripts\python -m FreightForcasting.simulated_live.database.sync_worker --dry-run
# After reviewing the result and authorizing this target
.\.venv\Scripts\python -m FreightForcasting.simulated_live.database.sync_worker --once
.\.venv\Scripts\python -m FreightForcasting.simulated_live.database.sync_worker --once
```

For research access the dashboard reads only `.env.research-projection`, which contains the projection-only connection and cluster identifiers. It does not load the worker credentials. To launch the dashboard:

```powershell
.\.venv\Scripts\python -m streamlit run sprint3_demo/app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Both schedulers are foreground processes and are intentionally not started by Compose. When separately authorized, start each command in its own PowerShell window from the repository root:

```powershell
# Publisher: startup reconciliation and 00:15 Asia/Kolkata.
.\.venv\Scripts\python -m FreightForcasting.automation.scheduler

# Database sync: startup reconciliation and 00:30 Asia/Kolkata.
. .\infra\research\load-env.ps1
$ledger = (Resolve-Path 'FreightForcasting/data/simulated_live/ledger/rolling_research_v2').Path
.\.venv\Scripts\python -m FreightForcasting.simulated_live.database.sync_scheduler --enable --workspace $ledger
```

Stop each foreground scheduler with Ctrl+C in its own window. After interruption, use the one-time publisher `python -m FreightForcasting.automation.main --once` if publications need recovery, then run the one-time sync worker above and inspect `python -m FreightForcasting.simulated_live.database.sync_health`. The scheduler uses workflow locks, bounded retries and publication verification; conflicts stop synchronization rather than replacing evidence.
