# FreightIQ Sprint 4 Foundation

Sprint 4 has a separate React/TypeScript frontend and FastAPI backend. The health API reports process health only: it does not establish database, forecast, or optimization readiness. Sprint 4 does not modify Sprint 1 data infrastructure, Sprint 2 forecasting, Sprint 3 optimization, existing contracts, datasets, models, or the Streamlit reviewer demo.

**Project:** FreightIQ · **Team:** Team Binary · **Assignment:** Dashboard 2 — Freight Forecasting only.

## Objective and scope

Dashboard 2 makes a frozen, evidence-backed freight benchmark reviewable: a user selects a verified route/vessel/commodity scenario and historical origin, asks for one supported 30- or 60-day target forecast, reviews the historical observations and quantile uncertainty, compares supported horizons and exports current evidence. The problem addressed is access to a reproducible **research forecast**, not live market or operational prediction. No new forecast equations, interpolated daily predictions, unsupported scenario combinations, optimization behavior or savings claims are introduced. Other dashboard routes remain team-owned placeholders.

## Responsibility and status

My assigned dashboard scope is **Dashboard 2 — Freight Forecasting**. Its Phase 2 UI is connected to the Phase 3 frozen-model API at `/freight-forecasting`. The service loads the existing `FrozenForecastAdapter(source="research_csv")`, exposes its verified 12-scenario capability matrix, and supports the frozen 30- and 60-day horizons. It returns one horizon-specific target point and does not interpolate daily forecasts. The other three dashboard routes remain team-owned placeholders.

**Phase 1 foundation status: COMPLETE.** The frontend, backend, routing, environment configuration, dependency manifests, lockfile, process-health endpoint, and local connectivity have been verified. This does not mean operational database access or published forecasts are ready.

**Phase 4 historical CSV integration: COMPLETE. Phase 5 comparison, metrics, uncertainty and session history: COMPLETE. Phase 6 CSV exports and freshness context: COMPLETE. Phase 7 regression and browser baseline: COMPLETE. Phase 8 documentation, expanded export checks, dependency reproduction and handover preparation: COMPLETE. PostgreSQL historical integration closure: COMPLETE for the verified synthetic research dataset.** Dashboard 2 explicitly selects `research_csv` or `database`. The existing Sprint 1 loaders are reused; the API does not ingest, interpolate or fall back across sources. Verified coverage is 21,912 records, 12 scenario combinations, 2021-01-01 through 2025-12-31, synthetic rates in USD/DMT, with no duplicate scenario-date keys. PostgreSQL and CSV API results are semantically identical for all 12 scenarios. This does not establish operational data readiness.

## Technology and upstream dependencies

- **Frontend:** React 19, TypeScript 6, Vite 8, Tailwind CSS 4, TanStack Query, Recharts, Lucide React, Vitest/Testing Library and Playwright.
- **Backend:** Python 3.13, FastAPI, Pydantic, Uvicorn and pytest.
- **Forecast:** existing Sprint 3 `FrozenForecastAdapter`; existing trained Sprint 2 LightGBM quantile models and frozen calibration artifacts. Sprint 4 does not train, tune or replace them.
- **Data/evaluation:** existing Sprint 1 research/DB loaders and frozen model evaluation artifact. Sprint 4 Python requirements are separate from root/Sprint 3 dependencies.

Sprint 4 is a thin interface and presentation layer—not a replacement for either forecasting or optimization. The Dashboard 2 API does not call optimization logic.

## Phase status

| Phase | Status | Scope/evidence |
| --- | --- | --- |
| 0 | Complete | Repository audit, Sprint 3 baseline and protected-file evidence. |
| 1 | Complete | Separate React/FastAPI foundation, routes, health client and isolated dependencies. |
| 2 | Complete | Freight Forecasting dashboard UI and states. |
| 3 | Complete | Existing frozen adapter/model integration. |
| 4 | Complete | Explicit historical research CSV path. |
| 5 | Complete | Metrics, uncertainty and independent two-horizon comparison. |
| 6 | Complete | CSV exports, freshness context and lazy bundle split. |
| 7 | Complete (original phase baseline) | 30 frontend tests, 30 backend tests, 15 browser checks, build/lint and regression evidence. The expanded final suites are recorded below: 31 frontend unit tests and 22 Playwright tests passed. |
| 8 | Complete | Final documentation, dependency verification, 22 browser checks including PostgreSQL persistence, reload, idempotency, saved-history CSV and untouched placeholder routes. |
| 9 | Complete | Dedicated PostgreSQL forecast-history persistence, isolated test schema, filters/details/restore/pagination and bounded server-backed exports. |

## Structure

This is the source/configuration tree; generated or ignored contents are excluded.

```text
sprint4/
├── .env.example
├── .gitignore
├── README.md
├── docs/SPRINT3_INTEGRATION_BOUNDARY.md
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── api/{__init__,forecasts,health,history,metrics}.py
│   │   ├── core/{__init__,config}.py
│   │   ├── schemas/{__init__,forecast,health,history,metrics}.py
│   │   └── services/{forecast_service,history_service,metrics_service}.py
│   └── tests/{test_forecasts,test_health,test_history,test_metrics}.py
└── frontend/
    ├── public/.gitkeep
    ├── components.json
    ├── eslint.config.js
    ├── index.html
    ├── package.json
    ├── package-lock.json
    ├── playwright.config.ts
    ├── tsconfig{,.app,.node}.json
    ├── vite.config.ts
    ├── e2e/freight-forecasting.pw.ts
    └── src/
        ├── AppRoutes.tsx
        ├── main.tsx
        ├── vite-env.d.ts
        ├── assets/styles.css
        ├── components/{ApiStatusPanel,DashboardPlaceholder}.tsx
        ├── dashboards/
        │   ├── ExecutiveOverview/index.tsx       # team-owned placeholder
        │   ├── SystemMonitoring/index.tsx         # team-owned placeholder
        │   ├── VesselOptimization/index.tsx       # team-owned placeholder
        │   └── FreightForecasting/
        │       ├── index.tsx
        │       ├── ForecastControls.tsx
        │       ├── ForecastSummary.tsx
        │       ├── FreightTrendChart.tsx
        │       ├── ModelPerformance.tsx
        │       ├── ForecastMetadata.tsx
        │       ├── ForecastHistory.tsx
        │       ├── ForecastComparison.tsx
        │       ├── ForecastInterpretation.tsx
        │       ├── DataFreshness.tsx
        │       ├── forecast-reference.ts
        │       ├── freightForecasting.css
        │       └── FreightForecasting.test.tsx
        ├── hooks/useApiHealth.ts
        ├── layouts/.gitkeep
        ├── pages/{LandingPage,LandingPage.test}.tsx
        ├── services/{api,forecastApi}.ts
        ├── test/setup.ts
        ├── types/{api,forecast-types}.ts
        └── utils/{csvExport,csvExport.test,forecastHistoryExport}.ts
```

Frontend folder responsibilities: `pages/` owns the landing page, `AppRoutes.tsx` owns route/lazy-loading composition, and `dashboards/` keeps each dashboard’s UI together. Shared UI lives in `components/`; API clients in `services/`; common domain types in `types/`; CSV generation in `utils/`; global styles in `assets/`; browser test setup in `test/`; and Playwright scenarios in top-level `e2e/`. The currently empty `public/` and `layouts/` directories are retained with `.gitkeep` for the team structure. The four dashboard directories and all dashboard behavior are unchanged.

Important responsibilities: `backend/app/main.py` assembles the process and sanitized errors; `backend/app/api/` defines HTTP routes; `backend/app/schemas/` defines strict contracts; `backend/app/services/forecast_service.py` wraps the frozen adapter; `history_service.py` validates explicit-source reads; and `metrics_service.py` reads the frozen evaluation rows. In the frontend, `FreightForecasting/index.tsx` owns dashboard state and query orchestration; the named components own focused visual sections; `forecastApi.ts` handles API payload mapping and response validation; `csvExport.ts` serializes safe CSV; and `e2e/freight-forecasting.pw.ts` exercises a real Chromium browser. `docs/SPRINT3_INTEGRATION_BOUNDARY.md` records the compatibility boundary.

## Prerequisites

- Node.js 24.x and npm 11.x are the supported frontend toolchain; verification used Node.js `v24.21.0` and npm `11.19.0`. Vite 8 declares support for Node `^20.19.0 || >=22.12.0`; the narrower project range reflects the version actually verified in this repository.
- Python 3.13 (`3.13.17` was used). Sprint 4 backend dependencies are isolated in `sprint4/backend/.venv/`; the existing root `.venv/` remains the Sprint 3 environment.
- Docker Desktop with Linux containers is needed for a fresh local PostgreSQL/TimescaleDB instance. Git, Python 3.13, Node.js 24 LTS, npm and Docker are checked by the common entry point. Windows and fresh-install verification are not claimed by the macOS-only results below.

## Cross-platform setup, launch and verification

Use this single Python entry point instead of copying a virtual environment between operating systems. It creates `sprint4/.env` from `.env.example` only when absent and never overwrites an existing file. The `.env` remains the only Sprint 4 application configuration file; keep database administrator credentials outside it. The Compose file is only for a fresh isolated local database and binds to loopback port 55433 with a persistent named volume. The setup command first reuses/starts the existing `freightiq-verification-db` container if it is present; it does not recreate it. A fresh empty database still needs approved historical data and the documented restricted roles/migrations before database tests can pass.

macOS Terminal (from the repository root):

```bash
python3.13 sprint4/scripts/freightiq.py setup
python3.13 sprint4/scripts/freightiq.py setup --start-database
python3.13 sprint4/scripts/freightiq.py run
python3.13 sprint4/scripts/freightiq.py verify
```

Windows PowerShell (from the repository root):

```powershell
py -3.13 .\sprint4\scripts\freightiq.py setup
py -3.13 .\sprint4\scripts\freightiq.py setup --start-database
py -3.13 .\sprint4\scripts\freightiq.py run
py -3.13 .\sprint4\scripts\freightiq.py verify
```

`setup` installs backend requirements into the local Sprint 4 virtual environment, runs `npm ci`, and installs the Playwright Chromium browser. Use `setup --check-only` to validate prerequisites and preserve/create `.env` without dependency installation. `setup --start-database` only starts the existing named verification container when found; otherwise it uses `sprint4/docker-compose.yml` and requires `POSTGRES_PASSWORD` to be supplied in the process environment. Never put that administrator secret into `.env`, source control, command history, or report output. The script refuses to attach to a different service already occupying the selected database port.

After setup, fill the two application URLs in the ignored `sprint4/.env` with approved, URL-encoded credentials. Both default examples target the isolated Sprint 4 endpoint on host port 55433; port 5433 is a separate database and must not be substituted. `DATABASE_URL` must use the dedicated historical read-only role; `FREIGHTIQ_FORECAST_HISTORY_DATABASE_URL` must use the separate restricted history role. The environment template contains placeholders, not working credentials. Database role provisioning still requires an administrator connection supplied privately to the existing provisioning scripts. Historical input must be restored from an approved source; an empty fresh database is not equivalent to verified market-data history.

`run` launches only the API and frontend processes it starts, refuses occupied application ports, waits for health/readiness and stops those child processes on Ctrl+C. `verify` authenticates both configured DB roles without printing connection strings, checks the least-privilege grants, then runs `pip check`, the backend suite against `sprint4_test`, frontend lint/unit/build and Playwright E2E. It fails when required DB configuration or connectivity is absent; database tests are not silently represented as passing. For an explicit interpreter override in direct Playwright runs, set `FREIGHTIQ_BACKEND_PYTHON` to an absolute path to the Sprint 4 virtual-environment Python executable (do not include shell quotes in the value).

The versioned Compose volume is `freightiq_verification_pgdata`. Do not run `docker compose down -v` or delete the volume. Existing records are never copied or fabricated by setup. The production/application schema is never used for test cleanup; test commands set `FREIGHTIQ_FORECAST_HISTORY_SCHEMA=sprint4_test`.

## Frontend setup and commands

The common setup entry point above creates the single local configuration from the tracked template only when `sprint4/.env` is absent; do not overwrite an existing `.env`. Privately fill `DATABASE_URL` with the approved historical read-only connection and `FREIGHTIQ_FORECAST_HISTORY_DATABASE_URL` with the restricted role on the isolated verification database. The checked-in template uses safe placeholders. The local file also carries the public `VITE_API_BASE_URL`; only variables prefixed `VITE_` are exposed to browser code. Vite loads this root file via `envDir`; it does not receive or bundle private variables.

Then, from the repository root:

```bash
cd sprint4/frontend
npm ci
npm run lint
npm run test
npm run build
npm run test:e2e
npm run dev -- --host 127.0.0.1 --port 5173
```

`VITE_API_BASE_URL` is a public frontend setting, not a secret. It defaults to `http://127.0.0.1:8000`. Do not create frontend-local env files. Playwright starts isolated services on 5174/8010 and selects the `sprint4_test` schema; it does not reuse a normal application server.

## Backend setup and commands

The common setup entry point above creates the permanent local environment. For manual setup, use the appropriate OS-specific commands from the repository root:

```bash
# macOS Terminal
python3.13 -m venv sprint4/backend/.venv
sprint4/backend/.venv/bin/python -m pip install -r sprint4/backend/requirements.txt
sprint4/backend/.venv/bin/python -m pip check
FREIGHTIQ_FORECAST_HISTORY_SCHEMA=sprint4_test sprint4/backend/.venv/bin/python -m pytest -q sprint4/backend/tests
```

```powershell
# Windows PowerShell
py -3.13 sprint4\scripts\freightiq.py setup
$env:FREIGHTIQ_FORECAST_HISTORY_SCHEMA = 'sprint4_test'
py -3.13 sprint4\backend\.venv\Scripts\python.exe -m pytest -q sprint4\backend\tests
Remove-Item Env:FREIGHTIQ_FORECAST_HISTORY_SCHEMA
```

`sprint4/backend/.venv/` is ignored by Git and separate from Sprint 3. Backend settings load `sprint4/.env` by an absolute path, independent of the working directory; direct runtime environment variables override file values. The existing read-only historical loader receives `DATABASE_URL` from the same central file. Forecast persistence uses the distinct `FREIGHTIQ_FORECAST_HISTORY_DATABASE_URL` and `FREIGHTIQ_FORECAST_HISTORY_SCHEMA` settings. The normal schema is `sprint4`; tests explicitly override it to `sprint4_test`. Migration/provisioning scripts also load the same root file, with runtime overrides supported for admin-only settings. Keep admin credentials out of `.env` and supply them only in a protected process environment when those scripts are deliberately run. `sprint4/.env` and local backups are ignored; `.env.example` is the only configuration template intended for Git.

### Forecast-history database setup

The versioned migration is `backend/migrations/001_forecast_history.sql`. It creates only the selected Sprint 4 schema, its migration ledger, and `forecast_history`; it is not run during FastAPI startup. First set the migration-only admin URL and a strong locally managed app-role password through the protected environment, then provision and migrate against an explicitly verified database identity:

```bash
# macOS Terminal, run from the repository root.
export FREIGHTIQ_FORECAST_HISTORY_MIGRATION_DATABASE_URL='<approved migration connection; never commit or print>'
export FREIGHTIQ_FORECAST_HISTORY_APP_PASSWORD='<locally managed secret>'
sprint4/backend/.venv/bin/python sprint4/backend/scripts/provision_history_role.py --expected-database freightiq --expected-system-identifier 7715548991061680161
sprint4/backend/.venv/bin/python sprint4/backend/scripts/apply_history_migrations.py --expected-database freightiq --expected-system-identifier 7715548991061680161 --schema sprint4
sprint4/backend/.venv/bin/python sprint4/backend/scripts/apply_history_migrations.py --expected-database freightiq --expected-system-identifier 7715548991061680161 --schema sprint4_test
unset FREIGHTIQ_FORECAST_HISTORY_MIGRATION_DATABASE_URL FREIGHTIQ_FORECAST_HISTORY_APP_PASSWORD
```

```powershell
# Windows PowerShell, from the repository root. Secure prompts keep input out of command history.
$secureUrl = Read-Host 'Migration connection' -AsSecureString
$securePassword = Read-Host 'History-role password' -AsSecureString
$urlPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureUrl)
$passwordPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
try {
  $env:FREIGHTIQ_FORECAST_HISTORY_MIGRATION_DATABASE_URL = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($urlPtr)
  $env:FREIGHTIQ_FORECAST_HISTORY_APP_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPtr)
  .\sprint4\backend\.venv\Scripts\python.exe sprint4\backend\scripts\provision_history_role.py --expected-database freightiq --expected-system-identifier 7715548991061680161
  .\sprint4\backend\.venv\Scripts\python.exe sprint4\backend\scripts\apply_history_migrations.py --expected-database freightiq --expected-system-identifier 7715548991061680161 --schema sprint4
  .\sprint4\backend\.venv\Scripts\python.exe sprint4\backend\scripts\apply_history_migrations.py --expected-database freightiq --expected-system-identifier 7715548991061680161 --schema sprint4_test
} finally {
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($urlPtr)
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPtr)
  Remove-Item Env:FREIGHTIQ_FORECAST_HISTORY_MIGRATION_DATABASE_URL,Env:FREIGHTIQ_FORECAST_HISTORY_APP_PASSWORD -ErrorAction SilentlyContinue
}
```

The migration runner checks both database name and PostgreSQL system identifier before DDL. The app role is non-superuser and receives `CONNECT`, schema `USAGE`, and table `SELECT`/`INSERT` only. It has no `UPDATE`, `DELETE`, schema-create, or role-create privilege. Keep the migration admin connection separate from the app URL. The verified local isolated instance is host port 55433; canonical port 5433 is a different cluster and is not the forecast-history target.

## API and connectivity

- Health: `GET http://127.0.0.1:8000/api/v1/health`
- Forecast capabilities: `GET http://127.0.0.1:8000/api/v1/forecasts/capabilities`
- Forecast: `POST http://127.0.0.1:8000/api/v1/forecasts`
- Saved forecast runs: `GET http://127.0.0.1:8000/api/v1/forecasts/runs?limit=20&offset=0`
- Saved forecast detail: `GET http://127.0.0.1:8000/api/v1/forecasts/runs/{forecast_id}`
- Historical observations: `GET http://127.0.0.1:8000/api/v1/forecasts/history?route_id=AUS-HYD-HLD&vessel_class=Handymax&commodity=thermal_coal&start_date=2025-01-01&end_date=2025-12-31&source=research_csv`
- Historical model evaluation: `GET http://127.0.0.1:8000/api/v1/forecasts/metrics?segment=all` (`segment=capesize` or `segment=non_capesize` selects the matching frozen evaluation rows)
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`
- Interactive docs: `http://127.0.0.1:8000/docs`

The health response is `{ "status": "ok", "service": "freightiq-api", "version": "0.1.0" }`. It is deliberately process-only. CORS permits local frontend origins on port 5173, GET and POST requests, and no credentials. Forecast errors use structured `{ "error": { "code", "message" } }` responses; model paths and stack traces are not returned.

Example forecast request (all values are synthetic research evidence):

```json
{
  "route_id": "AUS-HYD-HLD",
  "vessel_class": "Handymax",
  "commodity": "thermal_coal",
  "as_of_date": "2025-12-31",
  "horizon_days": 30
}
```

The response includes calibrated Q10/Q50/Q90, raw quantiles, target date, model/calibration/feature hashes, source classification, and applicable observation cutoff. Calibration provenance is returned as the artifact filename, not a local path. `USD/DMT` is preserved as supplied; no WMT conversion is applied.

The history endpoint returns observations in chronological order with the scenario, requested and available date ranges, count, assessment/latest dates, source identities, classification, and USD/DMT units. It accepts `source=research_csv` or `source=database`; database access reuses the existing read-only freight loader. An unavailable source returns HTTP 503 with no implicit source substitution. History means freight observations, not saved forecast runs. The frontend can export the exact currently selected and loaded observation window; it does not export database data while that source is unavailable.

The metrics endpoint reads the existing frozen `test_metrics.csv` artifact without recalculating, training, or changing it. It reports the `two_horizon_frozen` model’s 2025 synthetic test split, dates, source artifact, row counts, Q10/Q50/Q90 pinball losses, Q50 MAE/RMSE/MAPE, Q10–Q90 empirical coverage, and average interval width. The segment selector distinguishes the combined set, Capesize, and non-Capesize `original` rows. These are historical held-out test results, not live accuracy or commercial evidence. A missing or malformed artifact returns a sanitized 503 and is rendered unavailable.

The comparison action issues two actual forecast requests with identical route, vessel, commodity, and origin selections, one at each supported horizon. It shows each target-date quantile interval and the signed Q50 difference versus 30 days; it does not draw a continuous forecast curve. A successful validated forecast is inserted in the dedicated Sprint 4 table and appears in paginated server-backed history with filters, details, restore, refresh, and bounded CSV exports. Each explicit generation gets an `Idempotency-Key`; retries reuse that key and the stored JSONB response, while a conflicting payload returns HTTP 409. If storage is unavailable, the validated forecast still displays as unsaved with a retry action. Forecast history does not alter historical freight observations. Individual forecast and comparison exports remain tied to their exact successful model responses; historical observation export uses only its selected source/window. All CSV paths retain formula-injection protection, quoting, precision, safe filenames, and URL cleanup. The freshness and interpretation panels preserve the existing evidence boundary; per-request feature attribution is not available or fabricated.

## Sprint 4 frontend and backend verification

Run frontend checks from `sprint4/frontend/`: `npm ci`, `npm run lint`, `npm run test`, `npm run build`, and `npm run test:e2e`. Latest verified results: ESLint passed; Vitest 31 passed across 3 files; TypeScript/Vite build passed; Playwright 22 passed against the isolated test schema, including saved history after refresh, idempotency, CSV exports, explicit historical no-fallback behavior, and route placeholders. Responsive checks at 1920, 1440, 1024, 820 and 390 CSS pixels found no horizontal overflow. Playwright’s service endpoints are intentionally 5174/8010 and its backend uses `sprint4_test`.

Run backend checks through `python sprint4/scripts/freightiq.py verify` (or `py -3.13 sprint4/scripts/freightiq.py verify` on Windows). It selects `sprint4_test`; normal application records are stored only in `sprint4`.

Sprint 4 backend requirements pin the model runtime to the versions already present in the root environment: NumPy 2.4.1, Pandas 2.3.3, LightGBM 4.7.0, scikit-learn 1.9.0, SciPy 1.18.0, Joblib 1.5.3, and Psycopg 3.3.6. They are installed only in `sprint4/backend/.venv/`. Backend tests currently emit a non-blocking Starlette TestClient/HTTPX deprecation warning; the tests pass and no unrelated upgrade was introduced.

For a reproducible browser suite, install a Playwright-managed Chromium browser once with `npm exec playwright install chromium`, then run `npm run test:e2e`. The Playwright config starts the Sprint 4 API and frontend on isolated ports 8010 and 5174 and writes test output under the platform temporary directory; its API service selects `sprint4_test`. The suite covers actual health response, 30/60-day forecasts, saved-history reload, idempotency, verified Capesize selection, synthetic history, explicit unavailable database behavior without fallback, comparison and uncertainty semantics, saved record details/restore/filters, persisted-history CSV exports, reset, API unavailable/retry, origin bounds, and five viewport widths. Each downloaded CSV is parsed and checked against the matching API record.

Measured locally against the synthetic research source (one cold request followed by eight warm requests): capabilities cold 831.19 ms / warm median 0.56 ms; forecast 30-day cold 27.92 ms / warm median 23.67 ms; 365-point historical response cold 4.74 ms / warm median 4.28 ms (55,306 bytes); metrics cold 4.92 ms / warm median 0.53 ms; sequential 30+60-day comparison 47.47 ms. These are local process/request observations, not production SLO claims.

For local connectivity, start Uvicorn in one terminal and Vite in another using the commands above. The UI's “API connected” state comes from the real health response and is separate from forecast availability.

## Implemented data flow

```mermaid
flowchart LR
    U[Reviewer selects route, vessel class, commodity, origin and horizon] --> FE[React + TypeScript Dashboard 2]
    FE --> Q[TanStack Query and Forecast API client]
    Q --> API[FastAPI endpoints]
    API --> FS[Forecast service]
    FS --> AD[Existing Sprint 3 FrozenForecastAdapter]
    AD --> M[Existing frozen Sprint 2 LightGBM quantile models]
    M --> C[Existing calibration artifacts]
    C --> OUT[Calibrated Q10, Q50, Q90 at one target date]
    OUT --> UI[Summary, target interval, comparison, uncertainty and server-saved history]
    OUT --> EXP[CSV exports]
    CSV[Existing Sprint 1 research observation loader] --> HIST[Historical API]
    DB[(Configured PostgreSQL source)] -. explicit read-only request; unavailable .-> HIST
    HIST --> CHART[Historical series and observed target context]
    ART[Existing frozen test_metrics.csv] --> MET[Metrics API]
    MET --> PANEL[Historical test-split metrics panel]
```

The UI sends the selected inputs to the API client, which maps and validates the response before showing it. The forecast service calls the existing adapter and preserves model, calibration, feature-contract and source provenance. The historical API is a separate read-only data path: the CSV or database source must be selected; an unavailable database request does not fall back to CSV. The metrics endpoint reads existing artifact rows and does not recalculate model scores. API health only checks the API process.

## Verified acceptance and reviewer demo

- [x] The 12-scenario capability matrix is checked against the adapter support matrix.
- [x] All 12 verified scenarios × both supported horizons (30 and 60 days) pass at the 2025-12-31 reference origin: 24 scenario-horizon cases.
- [x] Point-in-time forecasts at 2024-12-31, 2025-06-30 and 2025-12-31 match adapter results and repeat deterministically for both horizons.
- [x] Historical CSV coverage is 21,912 records across 12 scenarios, 2021-01-01 through 2025-12-31, without duplicate scenario/date keys.
- [x] Forecast chart shows historical observations and one true target-date estimate/interval only; no invented daily forecast curve.
- [x] Metrics are read-only historical synthetic test-split evidence, not live accuracy.
- [x] Horizon comparison makes separate 30-day and 60-day model requests.
- [x] API errors, unavailable historical source, no-fallback state, stale forecast input, persistence failure/retry and reset behavior are covered.
- [x] Individual forecast, comparison, historical observation and persisted filtered/complete history exports are captured and inspected in a real browser.
- [x] Saved history survives browser refresh and backend process restart; repeated idempotency keys return the original saved forecast.
- [x] Responsive widths 1920/1440/1024/820/390 have no document-level horizontal overflow.
- [x] PostgreSQL/CSV semantic parity for all 12 supported scenarios — verified through the historical API.
- [ ] Production operational-data readiness — not established; the available observations are explicitly synthetic research data.
- [x] Durable server-side forecast history — actual PostgreSQL insert, detail/list retrieval, browser refresh, backend restart, duplicate retry and CSV checks passed.

### 5–7 minute demonstration sequence

1. State the scope: review of frozen research forecasts, not an operational market forecast.
2. Open `/freight-forecasting` with the local Vite and FastAPI services running.
3. Select `AUS-HYD-HLD` / `Handymax` / `thermal_coal`, origin `2025-12-31`, horizon 30 days; generate the forecast.
4. Explain Q10 as lower estimate, Q50 as median, Q90 as upper estimate, and the Q10–Q90 nominal central 80% interval. Explain that the chart has one target marker, not daily predicted values.
5. Show the historical series, synthetic source classification, model provenance and historical test-split metrics.
6. Select 60 days, generate, then run the 30/60 comparison to show independent target dates and outputs.
7. Review PostgreSQL-backed saved history, filter or restore a record, and export the filtered or bounded complete history.
8. Explain that Sprint 2 provides frozen LightGBM models and Sprint 3 provides the adapter boundary; Sprint 4 adds the API/UI only.
9. State limitations: synthetic research rates and no operational published-forecast readiness. The isolated read-only historical database is available on port 55433 and matches the research CSV semantically.

Reference output for the verified scenario `AUS-HYD-HLD` / `Handymax` / `thermal_coal`, origin `2025-12-31` (actual frozen adapter, synthetic research evidence; displayed rounded to two decimals):

| Horizon | Target | Q10 | Q50 | Q90 | Unit |
| ---: | --- | ---: | ---: | ---: | --- |
| 30 days | 2026-01-30 | 18.27 | 18.69 | 28.10 | USD/DMT |
| 60 days | 2026-03-01 | 17.59 | 18.63 | 28.35 | USD/DMT |

## Security, source integrity and limitations

Only `sprint4/.env.example` is intended for source control. The private `sprint4/.env`, backups, and `.env.*` files are ignored. Vite uses its default `VITE_` allowlist and does not serialize the environment object; database URLs and credentials are backend-only. The API does not return stack traces or local model paths. Forecast schemas reject extra fields and validate supported scenarios/horizons; CSV text values are protected against formula injection; CORS is restricted to local development origins and does not allow credentials. This is not a production security certification. The protected-file baseline contains 526 hashes, all of which matched in the final PostgreSQL closure check. No old observation or source rows were changed, no model was trained, no old schema or migration was touched, and no Sprint 1–3 implementation was changed. The authorized additive migration created only the dedicated Sprint 4 forecast-history table and ledger in new `sprint4` and `sprint4_test` schemas.

Known limitations: only synthetic research observations are available; Sprint 3 rolling publication evidence remains unavailable/stale; and the Starlette TestClient/HTTPX deprecation warning is non-blocking. The existing full Sprint 3 result is 199 collected, 171 passed, 1 pre-existing demo-comparability failure and 27 pre-existing publication/database setup errors. Dashboard historical retrieval is verified against PostgreSQL and CSV, while frozen forecast serving continues to use its existing research/model path.

## Cross-platform CI and branch protection

`.github/workflows/sprint4-cross-platform.yml` runs the full Sprint 4 verification matrix on `ubuntu-latest`, Apple Silicon `macos-26`, Intel `macos-15-intel`, and `windows-latest`, including real PostgreSQL-backed tests and Playwright. It serializes all matrix jobs because they share a disposable `sprint4_test` schema. Configure two repository Actions secrets before treating the workflow as ready:

- `FREIGHTIQ_CI_DATABASE_URL`: an approved isolated test-cluster URL for the historical read-only role.
- `FREIGHTIQ_CI_HISTORY_DATABASE_URL`: the same dedicated test database through the restricted forecast-history role.

The credentials must target a database separate from production and the local Sprint 4 verification volume. Tests write only into `sprint4_test`; the workflow fails explicitly if either secret is absent and never skips mandatory integration tests to appear green. Do not use the local `127.0.0.1` DSNs in Actions. The workflow targets port 5432 for the secured remote test endpoint; local setup remains on port 55433. Repository administrators must add the secrets through **Settings → Secrets and variables → Actions → New repository secret** and verify that the database grants match this README.

For the `sprint4` branch, repository administrators should enable branch protection/rulesets and require these four checks before merge: **Verify on ubuntu-latest**, **Verify on macos-26**, **Verify on macos-15-intel**, and **Verify on windows-latest**. Require the branch to be up to date and disallow bypass for ordinary contributors. Those settings and protected database credentials require repository-owner access and are not changed by this source-only task.

## GitHub handover

The current work is on `fix/cross-platform-compatibility`, created from the clean local `sprint4` tip `b12d88b`. The branch includes cross-platform source, setup, documentation and CI changes; the prior untracked verification report remains preserved and is updated for this task. Review the explicit final Git status and diff before submission. No files are staged and no commit/push/merge has been performed. Proposed commit message: `fix: make FreightIQ verification cross-platform`.

## Sprint 3 regression commands

Activate the repository root Python 3.13 virtual environment first (`source .venv/bin/activate` in macOS Terminal or `..venv\Scripts\Activate.ps1` in Windows PowerShell), then use the platform-neutral `python` commands below. Keep the Sprint 4 dependencies in `sprint4/backend/.venv/`:

```bash
python -m pip check
python -m pytest -q sprint3/tests
python -m sprint3.validation.run --mode deterministic --export-dir verification_output/freightiq-phase1-deterministic
python -m sprint3.validation.run --mode stochastic --export-dir verification_output/freightiq-phase1-stochastic
python -m sprint3.validation.run --mode forecast --export-dir verification_output/freightiq-phase1-forecast
python -m sprint3.validation.run --mode transfer --export-dir verification_output/freightiq-phase1-transfer
python -m sprint3.validation.run --mode explainability --export-dir verification_output/freightiq-phase1-explainability
```

The closure run collected 199 Sprint 3 tests: 171 passed, 1 failed, and 27 setup errors. This reproduces the recorded baseline, with the existing demo comparability failure and publication/database setup errors; none were suppressed or changed.

## Sprint 3 integration boundary

Future backend adapters should consume the versioned interfaces in `sprint3.optimization.final_recommendation.api_contract`, `sprint3/contracts/`, forecast adapters in `sprint3/optimization/freight_forecasting/`, and optimization interfaces under `sprint3/optimization/optimization/`. Do not duplicate optimization logic or expose Sprint 3 internals directly to the browser. Preserve `sprint3-recommendation-v1` semantics and provenance.

The active frozen forecast contract supports 30- and 60-day horizons; the experimental 1–60-day artifact is distinct. Forecasts and historical observations are synthetic research data. Historical observations are available from the checksummed CSV or explicit read-only PostgreSQL selection, and the UI shows the historical line, forecast-origin cutoff, and actual target-date median plus Q10–Q90 interval marker—never an interpolated forecast curve or continuous band. Successful forecast history is persisted separately in `sprint4.forecast_history`; no Sprint 1–3 observation table is modified. Do not claim operational forecasts, live vessel positions, real berth schedules, or verified real-world savings without approved evidence. See [the Sprint 3 integration boundary](docs/SPRINT3_INTEGRATION_BOUNDARY.md), [handover](../sprint3/docs/SPRINT4_HANDOVER.md), and [integration contract](../sprint3/docs/SPRINT4_INTEGRATION_CONTRACT.md).

## PostgreSQL integration closure

The configured `localhost:55433` endpoint was unavailable because the existing `freightiq-verification-db` container was stopped; its declared host-port mapping was 55433 → container 5432. Under the user's authorization, that existing container was started without changing its configuration or volume. It is the Dashboard 2 history target and remains available on host port 55433. The separate canonical Compose database `04_database-timescaledb-1` remains on port 5433 with a different PostgreSQL system identifier; it was inspected read-only and was not substituted. No volume was created, deleted, or replaced.

The existing read-only loader queried `freight_observations` joined to `data_sources`. Both expected synthetic sources total 21,912 observations across 12 scenarios, from 2021-01-01 through 2025-12-31, USD/DMT, and zero duplicate scenario-date keys. The API returned 1,826 points per scenario from both `source=database` and `source=research_csv`; all dates, numeric rates, units, source references, data classifications, and response scenario/coverage metadata matched. Storage-local `source_id`, `lane_id`, and `imported_at` differ and are intentionally not treated as cross-store semantic values. API `source_identity` now uses stable `source_reference`, not storage-local surrogate IDs.

The history container is the existing isolated cluster on port 55433. Migration `001_forecast_history.sql` was applied to schemas `sprint4` and `sprint4_test`, then reapplied twice to verify repeatability. The database role `freightiq_sprint4_history` is non-superuser and only has `USAGE` on the dedicated schema and `SELECT`/`INSERT` on `forecast_history`; it has no `UPDATE`/`DELETE`, DDL, role-create, or historical-table privilege. Migrations are never run during FastAPI startup.

The backend returns a validated forecast even when persistence fails, with `persistence_status=unsaved` and a sanitized retry message. A retry reuses its `Idempotency-Key` and returns the stored JSONB response; a conflicting payload returns HTTP 409. The table stores the UUID, UTC generation timestamp, scenario/origin/horizon/target, raw and calibrated quantiles, unit, model/calibration identity and hashes, feature cutoff, source/classification, idempotency key/request hash, and validated response snapshot. List APIs provide bounded pagination/filtering/newest-first ordering; no bulk-delete endpoint exists.

End-to-end verification generated reference 30/60-day outputs (`18.27 / 18.69 / 28.10` and `17.59 / 18.63 / 28.35` USD/DMT), verified live PostgreSQL inserts, then reread both IDs using detail and filtered-list APIs after stopping and restarting the backend process. These permanent records are confined to the new Sprint 4 table. Backend: `pip check` passed and 35 tests passed against `sprint4_test`; frontend lint/build passed and 31 unit tests passed; Playwright passed 22 checks against ports 8010/5174 and `sprint4_test`. Sprint 3 focused forecast tests: 15 passed; unified forecast validation passed. Protected hashes remain 526/526 and historical CSV/PostgreSQL parity 12/12. The existing full Sprint 3 baseline remains 199 collected, 171 passed, 1 known failure and 27 setup errors. No operational or production-readiness claim is made.

### Final Dashboard 2 submission inventory

New/changed source and docs are confined to `sprint4/`: the centralized `.env`/`.env.example`, backend settings/schema, forecast-history repository and API routes, migration and identity-checked migration/role-provisioning scripts, backend integration tests, frontend Vite configuration/API types/client, saved-history component/export utility/dashboard state, Playwright configuration/spec, focused UI tests, and this README. Redundant `backend/.env`, `backend/.env.example`, and `frontend/.env.example` were removed after loading and integration checks passed; no `frontend/.env.local` existed. The ignored `sprint4/.env` holds local connection values and is not part of the submission. The entire pre-existing `sprint4/` directory remains untracked at the repository level; explicitly review and stage only desired Sprint 4 files. No commit, push, or merge was performed.
