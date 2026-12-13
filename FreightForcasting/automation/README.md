# Rolling V2 research forecasts

This package extends the existing deterministic V2 trajectory in a separate local ledger and publishes the existing Phase 4A quantile forecasts. All output is `RESEARCH_ONLY_UNAPPROVED_SIMULATION`. Structural validation and successful replay verify software behavior. V2 remains statistically unapproved. The rolling stream has no operational admission path.

## Run from the repository root

Use the project virtual environment. `requirements.txt` pins APScheduler 3.11.2. The existing environment supplies NumPy, Pandas, LightGBM and the model's other dependencies. `pip check` verifies the installed dependency set.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt

# Process through the latest completed Asia/Kolkata calendar day.
& $py -B -m FreightForcasting.automation.main --once

# Inspect observation and forecast completeness independently.
& $py -B -m FreightForcasting.automation.main --status

# Run controlled research dates in a fresh, separate workspace.
$trial = Join-Path $env:TEMP ('freightiq-trial-' + [guid]::NewGuid().ToString('N'))
& $py -B -m FreightForcasting.automation.main --as-of 2026-12-06 --workspace $trial
& $py -B -m FreightForcasting.automation.main --as-of 2026-12-09 --workspace $trial
& $py -B -m FreightForcasting.automation.main --status --workspace $trial

# Foreground schedule after separate approval to start it.
& $py -B -m FreightForcasting.automation.scheduler
```

`--as-of` is the simulated local execution date. Its latest eligible observation is the previous calendar day. Explicit-date runs require a dedicated workspace outside the repository. Its persisted mode prevents a later real-clock run from continuing that simulated ledger. The default ledger is `FreightForcasting/data/simulated_live/ledger/rolling_research_v2/`, already covered by the existing ignore rule. The scheduler is a foreground process with startup catch-up and a daily 00:15 Asia/Kolkata trigger. APScheduler coalesces missed jobs, permits one job instance and uses a one-hour misfire grace period. The pipeline's workspace lock also excludes another CLI or scheduler process. Shutdown waits for an active run. An offline computer catches up when manually invoked or on scheduler startup.

## Storage and recovery

| Location under the workspace | Purpose |
|---|---|
| `observations/<revision>/` | Complete V2 CSV, generator checkpoint and generation manifest. The initial files are verified copies of the frozen release. |
| `state/current_observations.json` | Atomic pointer to the structurally validated revision and its three SHA-256 digests. |
| `forecasts/<origin>/` | Immutable 24-row `forecasts.csv` and `forecasts.json`, with a local publication record. |
| `manifests/forecasts/<origin>.json` | Final publication record with file digests and the exact original forecast data and metadata needed for repair. |
| `logs/<run-id>.json` | Structured execution record, including scheduled time, actual timing, per-date results, versions, failures and retry links. |

Each completed date advances the same V2 generator by one day. The wrapper stages the generator's cumulative output, validates the complete candidate and frozen prefix, then updates the observation pointer. Observation and forecast completeness are evaluated separately. A forecast failure can leave a valid observation revision in place. The next run then retries the missing origin with its original point-in-time window of `origin − 30` through `origin − 1`.

Forecast exports extend the 25 Phase 4A fields with the generator version, scheduled local time, execution kind, simulated-execution flag, and original run ID. Forecasts reconstructed for missed origins carry `RETROSPECTIVE_CATCH_UP`. `generated_at_utc` records when the forecast was actually scored. A recovery of a published forecast restores the original rows and timestamp, and its recovery time goes in a separate run log. Recovery requires exact agreement with the publication digests and refuses conflicting bytes. If the run log records a publication whose forecast batch and both manifest copies are missing, the run reports an integrity failure. Consumers should use complete publications whose files match the final manifest. An interrupted run record can retain `running`. The next reconciliation reads durable observations and forecasts to determine what actually completed.

Reconciliation is intended for a local filesystem. It reads and validates cumulative observation files and checks published forecast metadata, so I/O grows with retained history. Publication metadata retains the original rows to support exact repair even when both export files are missing. Identical reruns keep forecast files and their timestamps intact. A crash can leave an unreferenced staging or superseded observation directory, which is outside the active pointer.

## Tests and demonstration

```powershell
& $py -B -m unittest discover -s FreightForcasting/simulated_live/tests -v
& $py -B -m unittest discover -s FreightForcasting/simulated_live/automation/tests -v
$demo = Join-Path $env:TEMP ('freightiq-demo-' + [guid]::NewGuid().ToString('N'))
& $py -B -m FreightForcasting.simulated_live.automation.demo --output-dir $demo
```

The demonstration runs two temporary workspaces. One runs each day in sequence and the other skips two executions before catching up. It verifies equal forecasts after excluding execution-specific metadata, verifies the same observation trajectory, and checks that a repeat leaves the published files unchanged. The workspace and evidence remain research-only and require no TimescaleDB connection.

The original FreightForcasting.simulated_live.automation module paths remain available for existing integrations and commands.
