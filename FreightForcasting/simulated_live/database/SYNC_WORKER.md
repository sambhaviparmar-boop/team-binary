# Unified research database worker

The worker reads the rolling V2 ledger. It has no scheduler hook and does not generate forecasts. Provision research migrations 001 and 002 in the disposable loopback database `freightiq_research_test` before using the worker.

## Research roles

Set `FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID` and `FREIGHTIQ_CANONICAL_SYSTEM_ID` from independently verified cluster identities. Keep the existing `FREIGHTIQ_RESEARCH_SYNC_URL` and `FREIGHTIQ_FORECAST_SYNC_URL` for their separate append-only roles. A write run also requires `FREIGHTIQ_RESEARCH_WORKER_URL` for a dedicated login on the same endpoint. Give that login `USAGE` on `research`, `SELECT, INSERT` on the five tables below, and the existing cluster identity function access. Disallow elevated privileges, schema creation, and update, delete, or truncate permissions.

- `research.ingestion_runs`
- `research.synthetic_freight_observations`
- `research.pipeline_execution_logs`
- `research.forecast_archive_runs`
- `research.freight_forecasts`

## Commands

```powershell
& $py -B -m FreightForcasting.simulated_live.database.sync_worker --dry-run --workspace $ledgerCopy
& $py -B -m FreightForcasting.simulated_live.database.sync_worker --once --workspace $ledgerCopy
& $py -B -m FreightForcasting.simulated_live.database.sync_worker --status --workspace $ledgerCopy
```

Without `--workspace`, the worker reads the existing rolling ledger. Dry-run and status use read-only transactions and remain available while the writer owns the workflow lock. An unsealed origin, or one without finalized publishing or recovery evidence, stays pending publication. A finalized corrupt origin fails capture and identifies the origin and affected artifact.

## Ownership and recovery

A write run acquires PostgreSQL's two-key session advisory lock `(7615156, 132002)` before source capture. It holds that lock through ledger ingestion, execution-log ingestion, per-origin archive transactions, and committed-state verification. Each transaction switches to read-write, checks its own backend's workflow lock, and takes the existing transaction advisory lock. The manual observation and archive commands follow the same order and take ownership before source capture. The worker commits verified forecast origins separately. The standalone archive command retains its transaction for the supplied batch set.

The dedicated worker role lets both write stages and the ownership check use one physical connection. Closing or terminating that backend releases its lock and rolls back in-flight work, and a disconnected worker cannot submit further commands to that backend. A retry opens a fresh, verified connection and reacquires ownership. The lock coordinates the supported synchronization paths. A privileged database operator or an external client issuing raw SQL is outside that protocol.

Each retry uses the same captured snapshot after capture succeeds. The worker inspects committed record and audit identities before replay. It skips exact committed work and resumes missing operations. Previously committed forecast origins and successful audit IDs and timestamps remain intact. A process restart captures the current verified source and reconciles against the committed state. Recovery requires the source to retain the committed prefix. Conflicts, authorization failures, missing provenance, and incompatible schemas require investigation. No rollback deletes valid committed evidence.

Defaults are three retries with a 0.25-second initial backoff and a four-second cap. Each delay is sampled from zero through its capped exponential limit. Use `--max-retries`, `--retry-initial-seconds`, and `--retry-maximum-seconds` to configure the limits. The worker retries selected connection, serialization, deadlock, and restart errors. A competing session is reported as busy. Manual commands retain one retry for transient database errors.

The JSON report includes a worker UUID, start and completion times, retry count, lock outcome, completed and pending stages, error classification, recovery outcome, and acknowledged inserts and matches. A commit whose acknowledgement was lost is counted as matched when reconciliation verifies it. The last successful synchronization refers to the latest archive audit when finalized forecasts exist, or the latest ledger audit for an observation-only source. Use exit code 0 for synchronized, up-to-date, or pending work, 2 for busy, and 1 for integrity conflict, partial synchronization, exhausted retries, or failure.

## Read-only health report

```powershell
& $py -B -m FreightForcasting.simulated_live.database.sync_health --workspace $ledgerCopy
& $py -B -m FreightForcasting.simulated_live.database.sync_health --workspace $ledgerCopy --archive-stale-minutes 120 --sync-stale-minutes 2160
```

The health command emits version 1 JSON. It reuses worker status and its read-only database and sealed-source checks. It reports observation and forecast dates, missing row counts, pending publication and archive origins, and the oldest pending finalized publication's verified availability time and age. The default limits are 120 minutes for pending archive lag and 2,160 minutes (36 hours) since the last successful synchronization, allowing one daily cycle plus 12 hours. Both settings accept positive integer minutes. A measured age at the limit is stale.

The latest outcome comes from the latest completed ledger or archive audit. The last successful synchronization timestamp uses the worker's existing ledger/archive rule. The lock flag samples PostgreSQL's workflow lock, which a manual synchronization command can also hold. A lock observed after a recorded failure signals `RECOVERING`. The probe cannot identify the process holding the lock or confirm that it is retrying. Historical retry and lock-contention counts are JSON `null` because the worker does not persist those events. Other unknown measurements are also `null`.

| State | Rule in precedence order |
| --- | --- |
| `CONFLICT` | Source or database integrity evidence identifies a conflict. |
| `UNAVAILABLE` | The probe cannot verify the database or read the health evidence. |
| `RECOVERING` | The workflow lock is held and the latest completed audit failed. |
| `PENDING` | The workflow lock is held and there is no recorded latest failure. |
| `STALE` | The latest completed audit failed, or either age has reached its configured limit. |
| `PENDING` | There are missing observations, unpublished origins, finalized forecasts awaiting archive, or no successful audit. |
| `HEALTHY` | The source and archive agree and the successful synchronization is within its limit. |

The command exits 1 for `STALE`, `CONFLICT`, and `UNAVAILABLE`, and 0 otherwise. The JSON includes conflict identifiers and classified database status. It omits connection strings and stored payloads. The probe takes no workflow lock, writes no audit rows, and does not invoke the publisher or model.

The full regression requires the original private Sprint 3 CSVs, the protected historical notebooks, the ignored research fixtures, the verified Python environment, and disposable databases. The approved integration reproduction record contains the fixture checksums. The three ACL-related files match the recorded Phase 4 hashes. An independent Phase 4B.1 post-fix checksum manifest was unavailable.
