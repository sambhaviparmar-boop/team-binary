# Dashboard 1 teammate handover

Feature development is complete through Phase 7.3. Detailed teammate QA and final acceptance will occur after the approved handover branch is pushed. All data and results are synthetic research-only, operational_ready=false. Current delivery base is a846caf2152f1dce696a5dac93e17522ab723c11 plus the proposed Phase 7 files.

## Architecture and reading order

| Folder or file | Responsibility |
| --- | --- |
| frontend/src/dashboards/ExecutiveOverview/ExecutiveOverview.tsx | Explicit source selection and historical view |
| RollingResearchOverview.tsx | Authenticated archived research view |
| overviewApi.ts, researchApi.ts and hooks | Response validation, source identity, cancellation and stale-response protection |
| ForecastSnapshot.tsx, ResearchChart.tsx | Retrospective forecast and discrete uncertainty |
| TrendAnalytics.tsx, CohortComparison.tsx | Descriptive analytics, filters and existing CSV exports |
| OptimizationPanel.tsx, optimizationApi.ts, useOptimization.ts | Explicit Paradip research optimization |
| ReportActions.tsx, reportExport.ts | Validated snapshot CSVs and browser printing |
| EvidenceSummary.tsx | Evidence alerts, selection explanation and temporary session activity |
| backend/app/main.py | FastAPI composition root |
| backend/app/api/routes, schemas, services, database | HTTP contracts, orchestration and read-only adapters |
| backend/config/optimization_research/v1 | Pinned promoted synthetic fixture family |
| backend/scripts/read_research_workspace.py | Tracked authenticated research bridge |
| FreightForcasting | Preserved forecasting, frozen artifacts, CSV loading and research contracts |
| sprint3/optimization | Preserved candidate construction, feasibility, cost, solver and oracle |

Flow: source/filters → validated read-only response → analytics/forecast → explicit optimization → solver/oracle → research result and exports. Sources do not silently fall back. Activity is temporary; it is not a persisted audit history.

## Prerequisites and installation

Use a complete checkout with tracked synthetic data and model binaries. Verified backend platform is Windows AMD64, Python 3.13.7. Node >=22.12.0 and npm are required by frontend/package.json. The lockfile installs OR-Tools 9.15.6755; accepted SCIP runtime was 10.0.0 with SoPlex 8.0.0. Other platforms need compatibility verification.

Run commands from the repository root. For a fresh isolated backend environment:

```powershell
py -3.13 -m venv backend/.venv
& backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-lock.txt
& backend/.venv/Scripts/python.exe -m pip check
npm.cmd --prefix frontend ci
```

The backend lock includes runtime and test packages. requirements.txt declares runtime pins; requirements-dev.txt adds test tooling. Do not mix the external research environment into backend/.venv. Do not overwrite an existing team environment blindly.

## Data and database requirements

Historical CSV mode uses these tracked files and their adjacent existing validator/configuration/manifest:

- Data Collection/08_Code_and_Handover/scripts/FreightIQ_Freight_Forecasting_2021_2025_Calibrated.csv
- Data Collection/08_Code_and_Handover/scripts/capesize/FreightIQ_Capesize_2021_2025_Synthetic.csv

Required frozen files include:

- FreightForcasting/data/processed/models/quantile_models_capesize.joblib
- FreightForcasting/data/processed/models/quantile_models_capesize.interval_calibration.json
- FreightForcasting/data/processed/capesize_evaluation/interval_calibration_metrics.csv
- backend/config/optimization_research/v1/manifest.json and its referenced files

Preserve their paths and bytes. Do not regenerate or retrain them. Historical PostgreSQL requires an already provisioned database and read-only account from the database owner. The accepted benchmark is 21,912 observations, 12 series, three routes, 2021–2025 coverage. Existing SQL under Data Collection/04_Database documents schemas. Provisioning, migrations, permissions, Docker setup and restoration are collective integration tasks outside this handover.

Archived research requires the authentic external workspace with FreightForcasting/data/simulated_live/ledger/rolling_research_v2, required seed/checkpoint/publication artifacts, seals and the existing research database/projection. The ledger is not tracked in Git. Every production FreightForcasting Python file must match the dashboard checkout.

That workspace needs its own compatible .venv/Scripts/python.exe and existing requirements.txt dependencies. Arrange this with its owner; backend dependency installation alone does not configure archived research. Missing evidence intentionally produces unavailable states and must not be fabricated. Historical Research CSV is an explicit usable source without PostgreSQL; rolling research is unavailable until its prerequisites are supplied.

## Environment names, without values

Obtain all values privately from the owner.

| Name | Required location and purpose |
| --- | --- |
| DATABASE_URL | Backend process environment or ignored repository-root .env; authorized historical reader DSN |
| FREIGHTIQ_RESEARCH_ROOT | Backend process environment or ignored repository-root .env; laptop-local authentic workspace path |
| FREIGHTIQ_RESEARCH_HEALTH_URL | External workspace .env.research; authorized research health reader |
| FREIGHTIQ_FORECAST_PROJECTION_URL | External workspace .env.research-projection; authorized projection reader |
| FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID | External reader configuration; expected research database identity |
| FREIGHTIQ_CANONICAL_SYSTEM_ID | External reader configuration; canonical database identity guard |
| FREIGHTIQ_FRONTEND_LIVE_TEST | Optional test-process switch, set to 1 to enable live frontend research acceptance |

The bridge can use an already provisioned projection setting in .env.research if its separate file is inaccessible. Supply approved reader settings, not writer credentials. Do not alter ACLs to bypass restrictions. No VITE credential variables are required; Vite proxies API traffic locally.

## Start previews in separate terminals

Backend:

```powershell
& backend/.venv/Scripts/python.exe -B -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Frontend:

```powershell
npm.cmd --prefix frontend run dev
```

Dashboard is http://127.0.0.1:5173/#/executive-overview. Process health is http://127.0.0.1:8000/api/health. API documentation is http://127.0.0.1:8000/docs. Check ports before starting duplicates. Stop previews with Ctrl+C. Health indicates process liveness, while source responses establish data readiness. These commands do not activate schedulers.

## Existing verification commands

Use isolated pytest temporary directories:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$qaTemp = Join-Path $env:TEMP ('dashboard1-qa-' + [guid]::NewGuid())
& backend/.venv/Scripts/python.exe -m pytest backend/tests -q -p no:cacheprovider --basetemp $qaTemp
```

Existing solver/oracle regressions:

```powershell
$solverTests = @(Get-ChildItem sprint3/tests/test_*.py | Where-Object { $_.Name -match 'solver|oracle' } | ForEach-Object { $_.FullName })
$solverTemp = Join-Path $env:TEMP ('dashboard1-solver-' + [guid]::NewGuid())
& backend/.venv/Scripts/python.exe -m pytest @solverTests -q -p no:cacheprovider --basetemp $solverTemp
```

Frontend:

```powershell
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```

When both previews and authentic research prerequisites are available:

```powershell
$env:FREIGHTIQ_FRONTEND_LIVE_TEST='1'
npm.cmd --prefix frontend test -- --run src/dashboards/ExecutiveOverview/RollingResearchOverview.test.tsx
Remove-Item Env:FREIGHTIQ_FRONTEND_LIVE_TEST
```

Live backend tests may skip when configuration is absent. Investigate connection or contract failures without substituting data. Prefer sequential QA runs on resource-limited laptops. No full test suite was rerun while writing this guide.

## Known limitations and teammate QA

- Verify explicit sources, PostgreSQL/CSV parity, filters, forecasts and both horizons.
- Verify Paradip optimization, quantity/basis/moisture, candidate rejection, complete costs, oracle gating and unavailable savings.
- Exercise cancel/timeout/busy/retry and late-response handling.
- Check CSV values/formula protection, actual file saves, print pagination and warnings.
- Check alert evidence and temporary activity across refresh/source changes; canceled responses must not add entries.
- Perform keyboard, mobile/tablet and human screen-reader acceptance.
- Retain intermittent INVALID_RESPONSE as unresolved. No root cause or permanent fix is established.
- Retain two initial 5-second frontend timeouts from Phase 6. Both passed focused unchanged-limit reruns.
- Automated Chrome CSV saves canceled after byte transfer. Generated content and manual behavior were accepted; the automation limitation remains.
- Human screen-reader acceptance and Plotly helper SVG impact remain pending.
- Historical forecasts are retrospective. Archived replay requires its original eligible planning timestamp. Stale/stopped-source warnings must remain.
- Optimization configuration validity is 2026–2027. Historical forecast-driven optimization currently intersects it at origin 2026-01-01.
- Baseline savings stay unavailable until comparable complete cost scopes are independently established.
- Existing AnyIO/SWIG deprecations and Plotly bundle-size advisory remain.

Deployment, scheduler activation, catch-up automation and final multi-dashboard integration are excluded from individual Dashboard 1 delivery and will be handled collectively after all four dashboards merge. These activities belong exclusively to the shared integration roadmap after all four dashboards are merged; they are not part of the individual Dashboard 1 roadmap.

## Withheld references and approval boundary

The 76 withheld paths and six screenshots remain excluded. Existing backend/README.md and frontend/README.md edits were not included; this guide describes the current implementation. Withheld reports and diagnostic scripts are optional historical references. Withheld role SQL/admin scripts require separate review before inclusion or execution.

See docs/architecture/sprint4-phase7-report.md for the 13-path proposed commit allowlist. No branch or push was created during preparation. Explicit approval is required for staging/commit and later creation/push of feature/dashboard1-complete.
