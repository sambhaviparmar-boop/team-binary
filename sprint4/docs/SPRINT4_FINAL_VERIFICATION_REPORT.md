# FreightIQ Cross-Platform Compatibility and Final Verification

**Base:** `sprint4` (`b12d88b`)  
**Working branch:** `fix/cross-platform-compatibility`  
**Verification host:** macOS 26.6, Apple Silicon arm64; Python 3.13.17, Node.js 24.21.0, npm 11.19.0  
**Overall decision:** **BLOCKED** for cross-platform and cross-sprint submission. macOS Sprint 4 Dashboard 2 checks pass; Windows/Intel execution and Sprint 3 research prerequisites remain unresolved.

## Executive decisions

| Decision area | Status | Justification |
|---|---|---|
| Sprint 4 Dashboard 2 on this macOS host | **PASS** | Backend 35/35, frontend 31/31, Playwright 22/22, lint, build, PostgreSQL and least-privilege checks passed. Forecast-history persistence after backend restart was previously verified and no Sprint 4 behavior was changed in this task. |
| Sprint 4 Dashboard 2 cross-platform readiness | **BLOCKED** | The reported Windows failure/skips were not rerun on a Windows machine. There is no connected Windows host. Intel macOS CI is configured but has not run. |
| Overall cross-sprint integration | **BLOCKED** | Sprint 3 freshly reproduced 171 passed, 1 failed and 27 errors because the isolated research projection configuration/database and original rolling-ledger artifacts are absent. |
| Submission GO/NO-GO | **NO-GO** | Do not call the project fully cross-platform or cross-sprint ready until the external data/database inputs are restored and the required Windows, Intel macOS and CI results are green. |

No credentials, full DSNs, or passwords are recorded here. No commit, push, merge, or staging was performed. The existing `sprint4/.env` remains ignored. Frozen LightGBM models, calibration metadata, dashboard design, Sprint 3 business logic, and verified historical rows were not modified.

## Phase completion

| Phase | Status | Evidence / limitation |
|---|---|---|
| 1. Repository audit and branch | PASS | Confirmed the `sprint4` base, `origin` remote, working tree, dependencies, source, tests and setup files. Created `fix/cross-platform-compatibility` without discarding the existing report. |
| 2. OS/path portability | PASS for audited fixes | Playwright now resolves directories from its own config, detects the platform venv interpreter, supports validated absolute override `FREIGHTIQ_BACKEND_PYTHON`, safely quotes executable paths, and uses `os.tmpdir()`. The manifest and maintained SQL staging instructions no longer embed machine-specific paths. A source/config portability and credential scan passes. Full Windows execution remains blocked. |
| 3. Dependency standardization | PARTIAL | macOS arm64 fresh Sprint 4 venv setup, `npm ci`, both Python `pip check`s and `npm ls --depth=0` passed. Python 3.13, Node 24 and npm 11 are declared. Windows and Intel Mac wheel/install behavior has not been executed. |
| 4. Playwright platform compatibility | PASS on macOS | Full Playwright starts the backend and frontend on isolated ports 8010/5174; all 22 tests passed. Windows remains unverified. |
| 5. Frontend lazy-route failure | PASS on macOS; Windows pending | Replaced the route test's placeholder assertion with async checks for actual route content and the Dashboard 2 Generate Forecast control. The 7-test file passed three consecutive times. The complete frontend suite passed 31/31. Windows must rerun. |
| 6. Docker/PostgreSQL portability | PARTIAL | Existing `freightiq-verification-db` and named volume were reused; readiness/authentication and Compose syntax were verified. No fresh database was created. Windows Docker Desktop was reported unavailable and was not retested. |
| 7. Environment/setup | PARTIAL | Added a cross-platform setup/launch/verify entry point. Existing central ignored `.env` was retained. The template now points the historical reader to port 55433, not the unrelated port 5433. Windows credential setup was not run. |
| 8. Backend/database tests | PASS on macOS; Windows pending | Complete database-backed Sprint 4 backend suite passed 35/35 in `sprint4_test`. The five historical Windows skips are not claimed as resolved on Windows. |
| 9. Universal setup/run/verify | PARTIAL | Added `sprint4/scripts/freightiq.py`; setup checks/install, `run` and `verify` are implemented and the current macOS path is exercised. Windows shell/process behavior remains to be executed. |
| 10. Sprint 3 blockers | BLOCKED | Fresh full run still has the missing research projection config/database and absent original `rolling_research_v2` ledger. No history was fabricated or regenerated. |
| 11. Cross-platform CI | BLOCKED pending owner configuration | Added a Windows, Apple Silicon macOS, Intel macOS and Ubuntu workflow. It requires isolated GitHub Actions database secrets; these have not been provisioned and the workflow has not run. |
| 12. Fresh install/final sign-off | BLOCKED | The macOS check used the existing verification DB/volume, not a clean database. There was no actual Windows machine or Intel Mac in this session. Full acceptance requires both. |

## macOS actual verification results

| Check | Actual result |
|---|---:|
| Sprint 4 backend | **35 passed**, one non-blocking Starlette/HTTPX deprecation warning |
| Frontend lint | **Passed** |
| Frontend unit tests | **31 passed** across 3 files |
| Frontend production build | **Passed** (TypeScript and Vite) |
| Playwright E2E | **22 passed** using Chromium and the isolated `sprint4_test` schema |
| Previously failing lazy-route test | **7 passed × 3 consecutive runs** |
| Root Python `pip check` | **No broken requirements** |
| Sprint 4 backend Python `pip check` | **No broken requirements** |
| Frontend `npm ci` | **Passed**; 283 packages added, audit reported 0 vulnerabilities; npm emitted an optional `fsevents` install-script approval warning |
| Frontend `npm ls --depth=0` | **Passed** |
| Portability/security scan | **Passed** |
| Compose configuration validation | **Passed**; config-only, no new container started |

The final aggregate Sprint 4 verifier completed successfully. It authenticated both DB roles without showing credentials, checked least privilege, then ran `pip check`, backend, lint, frontend tests, build and E2E. The earlier aggregate attempt encountered a transient occupied Playwright port; after verifying it was no longer occupied, the no-reuse E2E run and final aggregate run both passed. No existing server was reused.

### PostgreSQL evidence

- Existing container `freightiq-verification-db` is running on host port **55433**; its existing `freightiq_verification_pgdata` volume was preserved. PostgreSQL accepts connections; the server-side port is 5432. The separate cluster on host port 5433 was not used.
- PostgreSQL has TimescaleDB **2.31.0**. `public.freight_observations` contains **21,912** rows.
- Schemas `sprint4` and `sprint4_test`, migration ledger entry `001_forecast_history.sql`, and both `forecast_history` tables are present.
- `freightiq_sprint4_reader` authenticated as a non-superuser. It has required public-schema usage and historical/source `SELECT`, but no schema creation or historical insert privilege.
- `freightiq_sprint4_history` authenticated as a non-superuser. In both Sprint 4 schemas it has `USAGE`, `SELECT` and `INSERT`, with no schema creation, `UPDATE`, `DELETE` or `TRUNCATE`. It has no elevated database role attributes or database-create privilege.
- Runtime application DSNs use those restricted roles. Migration credentials are separate. The previously exposed forecast-history credential had been rotated before this task; the new value was neither printed nor committed.
- E2E exercised PostgreSQL historical observations, saved forecast history, browser-refresh retrieval and idempotent retry. Persistence across a backend restart was verified in the prior Sprint 4 closure. No historical data was changed by this task; E2E inserts are confined to `sprint4_test`.
- Migrations are identity-guarded and versioned. Idempotent DDL and script review support fresh-database setup, but applying migrations to a newly created disposable database was not independently executed here.

### Forecast source decision

PostgreSQL is in approved Sprint 4 scope for **A. historical visualization** and **B. permanent forecast history**; both pass. **C. PostgreSQL model inference input is NOT APPLICABLE** to the approved plan: Sprint 4 explicitly retains `FrozenForecastAdapter(source="research_csv")` for frozen research forecasts. Existing CSV/DB observations were previously compared at 21,912 rows/12 scenarios with no model-field mismatches, and the 24 overlapping scenario/horizon outputs and calibration hashes matched. No new adapter is proposed or implemented. This does not claim point-in-time/provenance equivalence for future or newly ingested database rows.

## Windows and architecture comparison

The Windows figures below are the historical baseline supplied in the task, not fresh evidence from this run.

| Platform | Python / Node toolchain | Backend | Frontend unit | Playwright | PostgreSQL / Docker | Result |
|---|---|---:|---:|---:|---|---|
| macOS Apple Silicon (this host) | Python 3.13.17, Node 24.21.0, npm 11.19.0 | 35/35 | 31/31 | 22/22 | DB pass at 55433; existing volume reused | Sprint 4 functional PASS; no clean-database installation claim |
| Windows | Not available for fresh execution | Historical: 30 passed, 5 skipped | Historical: 30 passed, 1 failed | Historical: not run | Historical: Docker CLI and DB connectivity unavailable; `.env` missing | BLOCKED |
| macOS Intel | No Intel host available | Not run | Not run | Not run | Not run | BLOCKED; workflow targets `macos-15-intel` |
| Ubuntu CI | Not run | Not run | Not run | Not run | Requires remote isolated DB secrets | BLOCKED pending CI configuration |

The setup and CI changes do not make unexecuted platform checks pass. In particular, they do not resolve the reported Windows test failure or its five DB-dependent skips until Windows is provisioned and the tests are run there.

## Sprint 3 regression blocker and exact manual unblock

Fresh on this repository, `.venv/bin/python -m pytest -q sprint3/tests` produced **171 passed, 1 failed, 27 errors** (199 tests total). The failed case is `sprint3/tests/test_demo_comparability.py::test_replay_preserves_recorded_availability_and_research_status`: `ResearchTargetError` says the required distinct isolated research target/cluster identity is not configured. The 27 errors are fixture setup failures in `sprint3/tests/test_published_forecast_adapter.py`: the stable original publication cannot be captured from the missing rolling ledger.

Missing projection configuration (repo-root `.env.research-projection`, or protected process environment):

- `FREIGHTIQ_RESEARCH_PROJECTION_URL`
- `FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID`
- `FREIGHTIQ_CANONICAL_SYSTEM_ID`

The research target must be an isolated `freightiq_research_test` database on loopback at a dedicated non-default port, with TimescaleDB enabled and a test cluster ID distinct from the canonical ID. Do not use Sprint 4 port 55433 or the unrelated cluster at 5433. The isolated database also needs the populated `research.sprint3_forecast_projection` produced/restored from approved publication evidence.

Missing original artifact directory:

`FreightForcasting/data/simulated_live/ledger/rolling_research_v2/`

Required original state includes `state/workspace.json`, `state/current_observations.json`, revision-scoped `synthetic_freight_extension.csv`, `generator_checkpoint.json`, and `generation_manifest.json`, finalized run/publication records under `logs/`, sealed forecast files under `forecasts/<origin>/` (`forecasts.csv`, `forecasts.json`, `publication.json`), and `manifests/forecasts/<origin>.json`. The test requires an eligible sealed 24-row publication with original provenance and availability. This directory and a matching approved backup/artifact were not found. Documented generation code would create new synthetic history and is **not** a substitute.

**Manual action required:** the research-ledger owner or designated backup custodian must provide the original `rolling_research_v2` snapshot and the matching isolated research DB/projection backup. Restore the exact files and database records without editing or regenerating them; verify manifests, seals, cluster ID and projection identity. Then populate `.env.research-projection` privately with the three values above and rerun from the repository root (after activating the root Python 3.13 environment):

```text
python -m pytest -q sprint3/tests
```

If the owner cannot provide the snapshot or backup, Sprint 3 remains BLOCKED; do not fabricate, re-run the ledger generator as evidence, or substitute a Sprint 4 database.

## CI and owner actions

Added `.github/workflows/sprint4-cross-platform.yml` with Windows, Ubuntu, Apple Silicon `macos-26`, and Intel `macos-15-intel` jobs. The matrix installs the declared Python/Node toolchain, checks dependencies and path hygiene, and calls the verifier that refuses database skips. Jobs are serialized around a separate disposable remote test DB. No workflow run occurred in this task because the required protected test-cluster credentials are not configured.

Repository owners must create Actions secrets `FREIGHTIQ_CI_DATABASE_URL` (historical reader) and `FREIGHTIQ_CI_HISTORY_DATABASE_URL` (restricted history role), both pointing to approved isolated test data with `sprint4_test`, then verify the workflow on all four runners. Do not use local loopback URLs as GitHub secrets. Enable branch rules for `sprint4` requiring `Verify on ubuntu-latest`, `Verify on macos-26`, `Verify on macos-15-intel`, and `Verify on windows-latest`. These remote settings need owner access and were not changed here.

## Changed files and Git review

Changes are on `fix/cross-platform-compatibility`, based on local `sprint4` commit `b12d88b`:

- `sprint4/frontend/playwright.config.ts`: platform interpreter, config-relative working directories, validated override and OS temp output.
- `sprint4/frontend/src/pages/LandingPage.test.tsx`: async assertion for the real lazy Dashboard 2 route/control.
- `sprint4/frontend/package.json`: supported Node 24/npm 11 engines; no dependency versions were upgraded.
- `sprint4/scripts/freightiq.py`: common setup, launch and mandatory verification helper.
- `sprint4/scripts/check_portability.py`: source/config path and credential hygiene check.
- `sprint4/docker-compose.yml`: fresh isolated loopback TimescaleDB configuration with pinned Timescale 2.31.0/PostgreSQL 16 and named persistent volume; existing container is reused by setup.
- `sprint4/.env.example`: correct historical reader endpoint/role at 55433.
- `sprint4/README.md`: cross-platform setup, DB, CI and branch-protection instructions.
- `sprint3/docs/RUNBOOK.md`: activated Python commands and repo-relative outputs for both shells.
- `Data Collection/08_Code_and_Handover/scripts/ingest_weekly_indices.sql` and `Data Collection/README.md`: replace host `/tmp` staging with the tracked repo-relative CSV for a `psql` client run from repo root.
- `FreightForcasting/data/processed/full_long_manifest.json`: replace developer-specific absolute artifact path with a repository-relative path.
- `.github/workflows/sprint4-cross-platform.yml`: cross-platform verification workflow described above.
- This existing final verification report.

The manifest path change is directly relevant to the no-machine-specific-path requirement and should be included in this compatibility change; it does not alter dataset bytes or the frozen model. Test/build output and ignored `.env`/virtualenv files are not Git changes. No changes are staged or committed.

## Final disposition

**Sprint 4 Dashboard 2 on macOS: PASS.** **Sprint 4 cross-platform readiness: BLOCKED** until actual Windows and Intel macOS verification is complete. **Overall cross-sprint integration: BLOCKED** until the original research ledger and isolated projection inputs are restored and Sprint 3 is green. The project is **NO-GO for final cross-platform/cross-sprint submission** until those blockers are cleared.
