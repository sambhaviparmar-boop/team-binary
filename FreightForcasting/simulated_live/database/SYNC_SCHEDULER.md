# Research synchronization scheduler

The scheduler is a separate foreground process for the verified research database. The existing publisher keeps its 00:15 Asia/Kolkata schedule. The synchronization scheduler starts only with a supplied ledger path and `--enable`. Its daily job runs at 00:30 Asia/Kolkata by default. Startup reconciliation is enabled, missed daily triggers are coalesced, and a single one-shot follow-up is kept in memory when publication is late, the worker is busy, or the database is temporarily unavailable. Each follow-up stays inside the current window. Exhaustion is logged and reconciliation resumes on the next eligible startup or daily trigger.

The worker takes the existing PostgreSQL workflow lock across processes and verifies all seals and associated execution evidence. An overlapping process reports busy. A conflict or rejected target stops follow-ups for that window. The scheduler logs only selected JSON fields including outcome, retry count for that execution, lock outcome, pending origins and next follow-up. It does not record credentials, database error bodies or publication payloads. Capture the foreground output in an access-controlled local log if needed.

## Configuration

Provision migrations 001 and 002 and credentials through the approved research setup. Phase 4D.5D/E uses fresh disposable local PostgreSQL instances. Any future research deployment must separately approve the endpoint and pass the existing independent target checks. The current implementation requires `freightiq_research_test` on an approved loopback port other than 5432 or 5433 with a verified system identifier distinct from the canonical cluster.

| Setting | Value or role |
| --- | --- |
| `FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID`, `FREIGHTIQ_CANONICAL_SYSTEM_ID` | Independently observed PostgreSQL cluster identities. |
| `FREIGHTIQ_RESEARCH_SYNC_URL` | Existing append-only ledger role. |
| `FREIGHTIQ_FORECAST_SYNC_URL` | Existing append-only archive role. |
| `FREIGHTIQ_RESEARCH_WORKER_URL` | Combined append-only worker role on the same research endpoint. |
| `FREIGHTIQ_RESEARCH_HEALTH_URL` | Optional for backward compatibility. For a health-only process, grant `USAGE` on `research`, `EXECUTE` on `pg_control_system()`, and `SELECT` only on the five worker tables listed in [SYNC_WORKER.md](SYNC_WORKER.md). Omit the three writer URLs from that process. |
| `FREIGHTIQ_FORECAST_PROJECTION_URL` | Separate projection-only user for Sprint 3. |
| `--workspace` | Explicit ledger path. Only supply the disposable copy during verification. |
| `--timezone`, `--daily-time` | `Asia/Kolkata`, `00:30`. Expected publication dates follow the publisher's Asia/Kolkata calendar and schedule. |
| `--followup-minutes`, `--followup-window-minutes` | 15 and 120. A zero-minute window disables follow-ups. |
| `--max-retries`, `--retry-initial-seconds`, `--retry-maximum-seconds` | 3, 0.25, 4. Reuses the worker's bounded backoff. |
| `--shutdown-grace-seconds`, `--no-startup` | 30 seconds and startup reconciliation enabled. |
| Health `--archive-stale-minutes`, `--sync-stale-minutes` | 120 and 2160. |

Use a trusted secret store or local secret injection to populate URL environment variables. Avoid typing passwords on the command line. Verify health with the reader credential loaded, and configuration and synchronization with the scoped worker credentials loaded.

## PowerShell commands

Set `$py` to the verified environment's Python executable and `$ledgerCopy` to the verified disposable ledger copy. Run these from the isolated source checkout.

```powershell
$sync = 'FreightForcasting.simulated_live.database'
& $py -B -m "$sync.sync_scheduler" --check --workspace $ledgerCopy
& $py -B -m "$sync.sync_worker" --once --workspace $ledgerCopy
& $py -B -m "$sync.sync_health" --workspace $ledgerCopy --archive-stale-minutes 120 --sync-stale-minutes 2160
& $py -B -m "$sync.sync_scheduler" --enable --workspace $ledgerCopy --timezone 'Asia/Kolkata' --daily-time '00:30' --followup-minutes 15 --followup-window-minutes 120 --shutdown-grace-seconds 30
```

Press **Ctrl+C** or **Ctrl+Break** in the foreground PowerShell console to stop. The scheduler closes admission and waits for the worker process for the configured grace period. At timeout it terminates that process. PostgreSQL releases session locks and rolls back uncommitted work when it detects the disconnect. Previously committed evidence is preserved and the worker reconciles it on restart. If the foreground process itself has been forcibly killed, verify that any child worker has exited or let the lock protect against overlap before retrying. If the console is unresponsive, the forced shutdown command is `Stop-Process -Id $syncSchedulerPid` with the PID of the separate synchronization scheduler. Recover with the one-time command below.

To recover missed **synchronization** runs, execute the same `sync_worker --once` and inspect `sync_health`. To recover missed **publications** in a disposable live-clock copy, first run the original reconciler and then synchronize. On a simulated copy use an approved explicit `--as-of YYYY-MM-DD` date with the original publisher.

```powershell
& $py -B -m FreightForcasting.simulated_live.automation.run_daily --once --workspace $ledgerCopy
& $py -B -m "$sync.sync_worker" --once --workspace $ledgerCopy
& $py -B -m "$sync.sync_health" --workspace $ledgerCopy
& $py -B -m "$sync.sync_scheduler"
```

The final command confirms the scheduler is disabled. Only the disposable configuration is used for this phase.

### Future research deployment after approval

Set `$researchLedger` to the separately approved research ledger path. Load the approved scoped credentials into the relevant process and check configuration and health before enabling the separate schedule.

```powershell
$sync = 'FreightForcasting.simulated_live.database'
& $py -B -m "$sync.sync_scheduler" --check --workspace $researchLedger
& $py -B -m "$sync.sync_worker" --once --workspace $researchLedger
& $py -B -m "$sync.sync_health" --workspace $researchLedger
& $py -B -m "$sync.sync_scheduler" --enable --workspace $researchLedger
```

Run the scheduler in the foreground for the controlled deployment. Add the enable flag to a launch definition only after the separately approved deployment review.

## Rollback

Remove the `--enable` launch flag and stop the separate foreground scheduler with **Ctrl+C**. Restore the prior scheduler configuration. If shutdown interrupted a worker, check health and run a verified one-time replay after the workflow lock clears. Preserve committed observations, forecasts, and audit records. Verify that the original 00:15 publisher remains configured and can read its original ledger. No schema rollback is needed.

Complete regression requires the approved private Sprint 3 snapshots, five protected historical notebook versions, ignored research fixtures, the verified dependency environment, and disposable databases. The Phase 4 hashes cover the three ACL files. No independent Phase 4B.1 post-fix checksum manifest was available.
