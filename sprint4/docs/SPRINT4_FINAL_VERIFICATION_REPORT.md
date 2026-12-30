# Sprint 4 Functional Verification and Closure

**Verification date:** 2026-12-31
**Repository:** `sambhaviparmar-boop/team-binary`
**Branch at verification start:** `sprint4`
**Original verification starting commit:** `f055990c6a99652f8dd1fd3bccabefe1b6b431a3`
**Scope:** Sprint 4 verification and subsequent macOS regression at `94a27d2`. Application logic, Sprint 3 optimization, assertions and frozen models are unchanged.

## Closure summary

| Area | Result |
|---|---|
| Sprint 4 functional tests | **PASS — 88/88 passed** |
| Focused Sprint 3 regression | **PASS — 46/46 passed** |
| PostgreSQL history/read connectivity and role checks | **PASS — both roles authenticated again** |
| Saved forecast survives API restart | **PASS** |
| Frozen model integrity | **PASS** |
| Local API response-time measurements | **PASS; not a production load test** |
| Submission branch | `sprint4` targets `origin/sprint4` |
| Database backup and isolated recovery preflight | **PASS** |
| Live database binding | **PASS — loopback only** |
| Windows compatibility | **Deferred; not verified** |
| Full Sprint 3 suite | **PASS — 199/199 with fresh research evidence** |

Sprint 4 passed functional acceptance on macOS. This closure uses the completed suite results below and adds a live smoke check. All three services were already running. No container was started, stopped or replaced during this check.

## Functional results

The Sprint 4 total is the sum of the three completed suites:

| Suite | Result |
|---|---:|
| Backend | **35/35 passed** |
| Frontend unit tests | **31/31 passed** |
| Playwright / Chromium | **22/22 passed** |
| **Sprint 4 total** | **88/88 passed** |
| Focused Sprint 3 forecast/optimization regressions | **46/46 passed** |

Backend testing included the live forecast-history integration subset (**5/5 passed**). The frontend ESLint check and TypeScript/Vite production build passed. Playwright exercised 30-/60-day forecasts, PostgreSQL historical observations, saved-history refresh, exports, idempotency, error/retry behavior, no-fallback behavior, and responsive layouts. One non-blocking Starlette/httpx deprecation warning was emitted by the backend test run.

A saved forecast was written to the isolated `sprint4_test` schema. After restarting the API process, idempotent replay, detail retrieval, and filtered-list retrieval returned the same saved response. The historical observation table was read-only during these checks; test forecast writes were directed to `sprint4_test`.

### API timing

Measured against the local API on loopback with 20 requests per endpoint. Values are milliseconds; these figures are local functional measurements, not a service-level guarantee or production load test.

| Endpoint | p50 | p95 |
|---|---:|---:|
| Health | 0.5 | 0.6 |
| Forecast capabilities | 0.5 | 0.6 |
| Forecast metrics | 0.5 | 0.6 |
| Historical observations | 3.3 | 8.3 |
| Saved forecast runs | 9.2 | 12.8 |
| Forecast generation and save | 31.9 | 34.7 |

### Frozen-model integrity

The Sprint 4 adapter loaded the existing frozen artifacts and reported 12 supported scenarios and the 30-/60-day horizons. Runtime SHA-256 digests matched the checked-in expected artifact digests:

- Model `quantile_models_capesize.joblib`: `8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`
- Calibration `quantile_models_capesize.interval_calibration.json`: `8cb7db85b5031db9b6f68398bb19200e501fd4d50c9d597730a0f7e1565e1538`
- Feature contract: `3b59e71766b44bc96b13446162b7bb5ac7e452104df987b4ef7a843af3505bac`

The selected model and calibration files matched their Git `HEAD` objects. No model or Sprint 3 optimization file was modified.

## PostgreSQL connectivity, data, and security

During the completed functional verification, PostgreSQL accepted readiness checks and authenticated connections to database `freightiq` on port `55433`. The historical reader and forecast-history application roles authenticated as non-superusers. The reader was checked for read-only historical access; the history role was checked for `SELECT`/`INSERT` without `UPDATE`, `DELETE`, `TRUNCATE`, schema creation, or elevated database privileges.

### Live container and earlier security finding

Earlier inspection found an empty host IP on the old container, which would publish PostgreSQL on all interfaces. The current `freightiq-verification-db` has both configured and effective Docker mappings of `127.0.0.1:55433:5432`. Host listener inspection confirmed only IPv4 loopback on port 55433. No further binding change is needed.

- The original local volume `freightiq_verification_pgdata` is mounted read/write at `/var/lib/postgresql/data`. The initialization file `001_schema.sql` is mounted read-only.
- The existing Compose edits pin the live image to `timescale/timescaledb@sha256:322ae364eca3321cf2a48f1ef31213b87843413b3cf8feeebf54e999a26bb731`, select bridge networking, disable automatic restart and add the read-only SQL mount. The tracked file already specified loopback.
- Live PostgreSQL 16.15 reported database `freightiq` and system identifier `7715548991061680161`. Both configured roles authenticated over TCP as non-superusers. Of SELECT, INSERT, UPDATE, DELETE and TRUNCATE, `freightiq_sprint4_reader` had only SELECT on public.freight_observations. `freightiq_sprint4_history` had only SELECT and INSERT on both forecast tables.

| Table | Offline recovery | Live before smoke check | Live after |
|---|---:|---:|---:|
| public.freight_observations | 21,912 | 21,912 | 21,912 |
| sprint4.forecast_history | 6 | 6 | 6 |
| sprint4_test.forecast_history | 751 | 752 | 753 |

Chromium loaded the connected dashboard and generated a 30-day forecast. All seven API routes returned HTTP 200, covering health, capabilities, metrics, database history (December 2025, AUS-HYD-HLD, Handymax, thermal coal), generation, run list and detail. The dashboard confirmed permanent saving. The list and detail responses matched and an independent PostgreSQL connection found the same ID `e080c3f5-c2a7-46e8-90f3-b8f83d348079` in test history.

### Counts and identity evidence

The recovered pre-change snapshot reported **21,912** historical observations across 12 synthetic scenarios, **6** rows in `sprint4.forecast_history`, and **751** rows in `sprint4_test.forecast_history`. The database name is `freightiq`; the PostgreSQL system identifier is **7715548991061680161**, matching the migration scripts' expected identity. The recovered server reported PostgreSQL 16.15 and TimescaleDB 2.31.0. These are counts and identity from the restored offline snapshot captured while the original volume was stopped, before any container replacement.

### Backup, recovery, and required approval

No prior Sprint 4 `pg_dump`/`pg_restore` procedure or backup artifact was found in the inspected repository paths; external backups remain unknown. With approval for a local-only preflight, a physical offline backup and isolated recovery test were completed:

- The original container was stopped; its `freightiq_verification_pgdata` volume was mounted read-only for the archive operation.
- A **25 MB** archive of the **228.7 MB** volume was created with numeric ownership preserved, checked with `tar -tzf`, and SHA-256 verified: `c64ff7fbd26f9d9851488c40d139f4860c452a82dfc530e079e2a8943cc7d12c`.
- The protected archive is stored outside the repository with mode `0600`.
- The archive was restored to a separate retained volume, `freightiq_verification_pgdata_preflight_20261231`. The restored PostgreSQL copy started successfully using the recorded image digest, with `--network none` and no published ports.
- On the restored copy, the database name, system identifier, observation and history counts, and TimescaleDB/PostgreSQL versions matched the captured baseline. Reader and history role catalog privileges matched the expected least-privilege matrix. The temporary database process was stopped afterward; both the original and recovery volumes remain present.

The archive checksum was reconfirmed and both volumes still exist. The archive predates two test rows. Before any future replacement, obtain approval, record fresh counts and identity, and take a fresh consistent backup. For physical recovery, archive only a stopped cluster, restore into a new empty volume with numeric ownership preserved, start it isolated with the pinned image, then compare identity, versions, counts and grants before any cutover. Never restore over the live volume or remove volumes.

## macOS regression after research recovery, 31 December 2026

The [Sprint 3 recovery report](../../sprint3/reports/SPRINT3_FINAL_REPORT.md) records the real-clock publication run. It added 300 observations to 4,068 verified V2 inputs. The isolated `freightiq-integrated-research` cluster at `127.0.0.1:55437` uses `freightiq_research_test` and the `research` schema. Synchronization inserted 4,368 observations, 624 forecasts across 26 origins and one execution log. The second run inserted zero rows. Only 31 December qualified for same-day replay. The other 25 origins were retrospective. Original historical availability remains unverified.

The previously unsuccessful 28 tests passed, followed by **199/199 Sprint 3 tests** with zero skips, failures or errors. The earlier 46-case subset is included in the full suite. Separate synthetic acceptance scenario S2 remains blocked by missing Dhamra inputs and forecast support.

The first Sprint 4 run reached a Vite project lock held by the live dashboard. The approved rerun used a temporary copy of the frontend and launcher, the existing backend and test ports 5174 and 8010. The unchanged command `python3.13 sprint4/scripts/freightiq.py verify` passed with restricted PostgreSQL roles on a disposable loopback instance. The historical inputs came from read-only copies of 21,912 observations and seven source records. The existing migration initialized isolated history tables. All 99 test history rows remained on the temporary instance until shutdown.

| Check | Rerun result |
|---|---|
| Backend including history integration | 35/35 passed, one warning |
| Frontend | 31/31 passed |
| Playwright Chromium | 22/22 passed |
| Total | **88/88 passed**, no skips |
| ESLint and production build | Passed |
| Frozen model and calibration SHA-256 | Matched the digests above |

After verification, the live dashboard returned HTTP 200 and API health returned ok. All seven normal saved runs matched the database IDs and each detail response matched its list entry. Existing test history remained at 753 rows. The earlier smoke check and timing results above describe the original verification.

## Deferred platforms and application startup

Windows compatibility remains deferred as requested. No Windows run was performed in this verification; no cross-platform readiness claim is made.

The dashboard is running at `http://127.0.0.1:5173/freight-forecasting` and health at `http://127.0.0.1:8000/api/v1/health`. After the isolated smoke check, the shared launcher restarted FastAPI and React without the test override. PostgreSQL stayed running. The API listed all six IDs from `sprint4.forecast_history`, and each detail response matched its list entry. All 753 test rows remained in `sprint4_test`. The automated verification workflow retains its test override.

For a later cold start from the repository root, confirm the same volume and loopback binding first. Start the existing container only if stopped, wait for readiness, then run the launcher with the existing private Sprint 4 environment.

```sh
docker start freightiq-verification-db
docker exec freightiq-verification-db pg_isready -U freightiq -d freightiq
unset FREIGHTIQ_FORECAST_HISTORY_SCHEMA
sprint4/backend/.venv/bin/python sprint4/scripts/freightiq.py run
```

## Git and submission status

The original submission included Compose and this report. The subsequent recovery changes only `sprint3/reports/SPRINT3_FINAL_REPORT.md` and this report on `sprint4`. The combined macOS regression passed **287/287** with no failures, errors or skips. The [tested research restore procedure](../../sprint3/reports/SPRINT3_FINAL_REPORT.md#restoring-the-31-december-research-snapshot-on-another-mac) covers the fresh snapshot. The original historical publication archive is unavailable and Dhamra S2 still needs external inputs. Windows verification remains deferred.
