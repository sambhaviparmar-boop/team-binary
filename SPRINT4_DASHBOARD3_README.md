# FreightIQ Dashboard 3 — Vessel and Berth Optimization

Dashboard 3 compares ways to move a coal shipment to an Indian port. It recommends the lowest-cost eligible plan in the selected demonstration scope and explains why other candidates were excluded. It can compare fixed-cost voyages, evaluate supplied coastal transport options, or compare booking dates under freight and congestion uncertainty. The dashboard is a standalone Sprint 4 application that uses the existing Sprint 3 optimization engine.

**Scope.** The freight history, vessel and berth assumptions, schedules, tariffs and tides used for these recommendations are synthetic research inputs. A verified recommendation is valid within those inputs. It is unsuitable for commercial booking or operational dispatch.

## Technology stack

| Technology | Purpose |
|---|---|
| React, TypeScript, Vite | Render the form and results, check frontend types, and serve or build the frontend. |
| CSS, Tailwind CSS Vite plugin | Style the standalone dashboard and its desktop and mobile layouts. |
| Leaflet, React Leaflet, OpenStreetMap | Draw port markers and schematic route lines over a geographic basemap. |
| Python, FastAPI, Pydantic, Uvicorn | Serve the API, validate requests and run the application locally. |
| OR-Tools with SCIP | Solve Sprint 3's candidate selection models. A separate Sprint 3 oracle checks solver results. |
| PostgreSQL, Psycopg, python-dotenv | Load validated freight observations over a read-only connection and read local configuration. |
| pandas, NumPy, joblib, LightGBM, scikit-learn and SciPy | Prepare historical inputs and run the existing frozen forecast and calibration pipeline. |

## How the dashboard works

```mermaid
flowchart LR
    A[dashboard3.tsx] --> B[VesselOptimizationDashboard.tsx]
    B <--> C[optimizationApi.ts]
    C <-->|HTTP| D[main.py and route vessel_optimization.py]
    D --> E[schema vessel_optimization.py]
    D --> F[service vessel_optimization.py]
    F --> G[transportation_example.py, stochastic_vessel.py, vessel_baselines.py]
    F --> H[Sprint 3 solver.py and oracle.py]
    G --> H
    G --> I[freight_data.py and frozen models]
    I -->|Read-only for future bookings| J[(PostgreSQL freight history)]
    B --> K[OptimizationResults.tsx and TransportationMap.tsx]
```

1. `index.html` loads `dashboard3.tsx`, which mounts the dashboard. `optimizationApi.ts` checks API health and loads the catalog. The form uses the catalog to show destinations, synthetic berths, vessel candidates and available scenario choices.
2. The user enters a shipment and runs it. The dashboard validates the form, disables controls during submission and sends the request through `optimizationApi.ts`. Changing the inputs clears obsolete results, and a late response cannot replace a newer shipment's result.
3. FastAPI passes the request through the Pydantic schema and dispatches it through the vessel optimization service. Dashboard 3 prepares the inputs for the selected workflow and uses existing Sprint 3 physical checks, costing and solver functions.
4. Sprint 3's independent oracle checks the selected plan and cost within the eligible evaluated set. The response includes feasibility, the plan and costs where available, rejected candidates, assumptions and provenance. Missing data and infeasibility report reasons without a price.
5. `OptimizationResults.tsx` displays the recommendation, alternatives, cost breakdown, applicable comparison and risk. `TransportationMap.tsx` uses the selected port and returned legs. A priced result also enables a What-if rerun.

## Modes and supported scope

| Mode | What is evaluated | Supported scope |
|---|---|---|
| Deterministic direct | Selects an eligible vessel for a single voyage using existing fixed rates. A dated request checks delivery against the applicable modeled schedule. | Paradip and Visakhapatnam, coking and thermal coal, priced Supramax and Panamax. Capesize fails the synthetic berth checks and Handymax lacks compatible pricing there. At Haldia, the authored December 2026 coking-coal Handymax fixture evaluates the coastal **Paradip → Haldia** voyage and its dated tide. |
| Deterministic transportation | Compares complete alternatives using the direct, tide or transfer times and charges already defined for them. | Final destination Haldia, coking coal, using either the **Haldia direct, tide and lighterage** or **Dhamra transshipment to Haldia** context. Dhamra is an intermediate port. The Dhamra timetable is for a 10,000 WMT parcel. Other destinations lack priced transportation contexts. |
| Stochastic | Selects a vessel and booking date together by minimizing expected total cost across freight and congestion scenarios. | The supported historical assessment is **2025-09-01**. Paradip and Visakhapatnam each have forecasts for Panamax and Capesize for both coal types and Supramax for thermal coal. Haldia has thermal coal forecasts for Handymax and Supramax and requires explicit synthetic tide opt-in for the verified booking example. All four Capesize series produce forecasts but the ships fail berth checks. |

## Inputs and results

| Input | How it is used |
|---|---|
| Destination, vessel candidates and berth | Choose a destination and one or more vessel classes. The form shows its associated **synthetic** berth in a read-only field and updates it when the port changes. The engine retains the internal berth ID and checks ship and berth compatibility. The origin display describes the evaluated scope or gives Hay Point, Australia as reference context. |
| Commodity, quantity, weight basis and moisture | Select coking or thermal coal within the chosen scope. Enter positive cargo tonnage and moisture from 0% up to but below 100%. WMT means wet metric tonnes and DMT means dry metric tonnes. At 8% moisture, 10,000 WMT equals 9,200 DMT. Weight conversion uses the dry fraction, `1 − moisture / 100`. The engine checks intake against wet tonnes and uses dry tonnes for the fixture freight rates. |
| Assessment date and delivery date | Use the assessment as the planning or forecast reference and the delivery date as the deadline. The form requires both dates in order. Authored schedules and modeled timings must fit the deadline. |
| Transportation context | Select a Haldia context for a priced transportation comparison. The physical preview can report limits but cannot price an unsupported route. |
| Booking options and synthetic Haldia tide | Select any nonempty subset of immediate, +30 and +60 days. Haldia's historical booking demo requires the explicitly labeled 8 m synthetic tide assumption. |

For a priced shipment, the result shows the recommended vessel and berth or transportation plan, cost in USD, charge lines, priced alternatives, rejected candidates, reasons and source information. Stochastic results show expected cost, booking comparisons, available Q10/Q50/Q90 freight rates and scenario risk. Q10, Q50 and Q90 represent lower, median and upper forecast quantiles. The displayed risk reflects the modeled scenarios, including expected cost, range and dispersion.

The engine screens wet cargo intake, loaded draft, vessel length and beam, commodity and berth compatibility, applicable tide windows and schedules. It also checks handoff times, receiving capacity and delivery deadlines for authored transfers. A positive-probability stochastic scenario that misses the delivery deadline can exclude its booking option. The historical fixture weights freight quantiles at 30% / 40% / 30% and congestion waits of 0 / 3 / 6 days at 70% / 20% / 10%. Expected cost weights each joint scenario by its probability. Its waiting tariff is USD 800/day and demurrage charges USD 1,000 per day above 10 days of allowed laytime, using four port days plus applicable waiting. These numbers are scoped assumptions. The optimizer minimizes expected cost and reports risk from the selected plan.

### Comparisons and savings

- **B0** applies the immediate Panamax policy to comparable Paradip direct shipments. **B1** applies a rule-of-thumb vessel policy within the same eligible shipment scope. The Haldia transportation example can use the verified lighterage plan as B1. A missing or noncomparable policy displays its reason.
- Deterministic savings equal baseline cost minus optimized cost. The percentage divides savings by the baseline cost. The baseline chart compares like-for-like costs in USD. In the Haldia transportation example, USD 736,938.29 minus USD 729,112.00 gives USD 7,826.29 in B1 savings.
- Stochastic savings compare the cheapest feasible immediate option with the recommended expected cost from the same request. A missing or excluded immediate option makes the comparison unavailable. There is no stochastic B0/B1.

### What-if and maps

- After a priced result, **What-if Analysis** starts with the original quantity and moisture. **Run What-if** sends another complete optimization using the original basis, dates, ports, vessels and booking choices. It compares the selected vessel, cost or expected cost, and the USD and percentage difference relative to the original. A different recommendation is possible. The original remains visible, infeasible reruns show reasons, and **Reset** restores the original shipment values in the What-if controls.
- **Overview Map** shows the reference origin and destination where applicable. Haldia deterministic direct shows its evaluated Paradip origin. **Detailed Port Map** labels Paradip, Visakhapatnam, Haldia and Dhamra. Both views fit their relevant markers and routes. Transportation plots returned legs, switches to detailed view for transshipment, and keeps alternate lighterage and tide visualization where supplied. These are schematic lines. No sailing track or unreported transfer location is inferred.

## Data and PostgreSQL configuration

Dashboard 3 uses the existing `sprint3/config/`, validation fixtures and transfer fixtures for its physical and fixed-cost assumptions. Future-booking forecasts call the Sprint 3 `FrozenForecastAdapter` in database mode. The existing `FreightForcasting/freight_data.py` loader validates the observation snapshot, and the frozen model and calibration assets produce the forecast quantiles. The catalog reads the known series definitions without connecting to PostgreSQL. The verified restore contains **21,912 synthetic daily freight observations** from **2021-01-01 through 2025-12-31**, in **12 series**. Its other data does not furnish operational schedules, tides, tariffs or berths to Dashboard 3.

Set `FREIGHTIQ_FORECAST_DATABASE_URL` in the backend process environment or the private repository-root `.env` using an authorized PostgreSQL connection URL with explicit host, port, database and user. Supply connection credentials through the approved secret configuration. The process value takes priority over `.env`. The service preserves connection parameters such as SSL mode and enforces read-only transactions. Keep environment files and credentials out of Git, terminal output and shared logs.

With the override unset, the local restored example uses `localhost:5433`, database `freightiq_restore` and user `freightiq`. The root `.env` supplies its authorized password through `PGPASSWORD`, `POSTGRES_PASSWORD`, or the password from a `DATABASE_URL` configured for that user. The legacy URL's port `55433` does not change the restore target. Teammates should use the named override for their own approved endpoint. A process environment change requires restarting the backend.

Both deterministic modes and the immediate-only synthetic booking work independently of PostgreSQL. Requests that include a future booking horizon need the complete authorized history and compatible frozen files. An unavailable or incomplete database produces a missing-data result without a cost or CSV fallback.

## Install and start locally

Use a full checkout with the existing Sprint 3 modules, data and frozen model files. The clean Windows check used Python **3.13.17**, Node.js **24.14.0** and npm **11.9.0**. Package installation needs access to the dependencies or a populated package cache. An authorized restored PostgreSQL instance is needed only for the future-booking demos. Map tiles need internet access. Port markers and route overlays remain available if tiles fail to load.

From the repository root in PowerShell, install and start the backend. The external virtual environment keeps dependencies out of the checkout.

```powershell
py -3.13 -m venv ..\.freightiq-backend-venv
..\.freightiq-backend-venv\Scripts\python.exe -m pip install -r backend/requirements.txt
..\.freightiq-backend-venv\Scripts\python.exe -m pip check
..\.freightiq-backend-venv\Scripts\python.exe -B -m backend.app.check_sprint3
..\.freightiq-backend-venv\Scripts\python.exe -B -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

From the repository root in a second PowerShell terminal, start the frontend and open `http://127.0.0.1:5173`.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1
```

The frontend defaults to `http://127.0.0.1:8000`. When using a different API base, set `VITE_BACKEND_URL` before launching Vite or building. If the browser uses a different frontend origin, set `FREIGHTIQ_FRONTEND_ORIGIN` for the backend to allow that origin. The two default port-5173 loopback origins are allowed.

From `frontend`, run the type check and production build with the following commands. The build also checks TypeScript and writes generated assets to `dist/`.

```powershell
npm.cmd exec -- tsc --noEmit
npm.cmd run build
```

## Active API

| Method and path | Purpose |
|---|---|
| `GET /health` | Check whether the API process responds. It does not check database readiness. |
| `GET /api/v1/vessel-optimization/catalog` | Return destinations, synthetic berths, vessel and commodity choices, transportation scopes and forecast series metadata. |
| `POST /api/v1/vessel-optimization/optimize` | Run any of the three modes with the assessment, cargo, planning options, optional API delivery deadline and mode-specific inputs. The same endpoint handles What-if reruns. |

Use `/docs` or `/openapi.json` on the backend to inspect the live contract. The UI requires a delivery date. An HTTP 200 result can be `OPTIMAL`, `INFEASIBLE` or `INSUFFICIENT_DATA`. Malformed inputs produce HTTP 422. An unavailable solver or an unexpected verification failure produces an HTTP error, with the dashboard displaying an error message.

## Verified demonstration scenarios

Use WMT and the exact dates shown. Select the indicated vessel candidates, then choose **Run Optimization**. All prices are USD. Booking results are expected costs. The PostgreSQL booking demos use immediate, +30 and +60 together.

| Mode and destination | Commodity and vessel candidates | Quantity and moisture | Assessment → delivery | Expected result |
|---|---|---|---|---|
| Direct, Paradip | Coking coal, Supramax / Panamax / Capesize | 10,000 WMT, 8% | 2026-12-05 → 2026-12-12 | Supramax **920,500.00**. Capesize rejected on beam. Using 9,200 DMT at the same moisture gives the same cost. B0 and B1 are comparable. |
| Direct, Haldia | Coking coal, Handymax alone or all four vessel classes | 10,000 WMT, 10% | 2026-12-04 → 2026-12-05 | Handymax **729,112.00**, Paradip → Haldia, 18-hour voyage with two hours of tide waiting. |
| Transportation, Haldia direct, tide and lighterage | Coking coal, Handymax / Panamax | 10,000 WMT, 10% | 2026-12-05 → 2026-12-05 | Handymax direct **729,112.00**, lighterage alternative **736,938.29** and B1 savings **7,826.29**. |
| Transportation, Haldia direct, tide and lighterage | Coking coal, Panamax alone | 6,000 WMT, 10% | 2026-12-05 → 2026-12-05 | Tide-dependent direct **437,512.00**. |
| Transportation, Dhamra transshipment to Haldia | Coking coal, Handymax / Supramax | 10,000 WMT, 10% | 2026-12-05 → 2026-12-10 | Transshipment **1,488,299.00**, Paradip → Dhamra → Haldia. The map opens in detailed view. |
| Stochastic, Paradip | Coking coal, Panamax | 10,000 WMT, 8% | 2025-09-01 → 2025-11-20 | +60 at **227,926.03**. |
| Stochastic, Visakhapatnam | Thermal coal, Panamax | 10,000 WMT, 8% | 2025-09-01 → 2025-11-20 | +60 at **207,703.63**. What-if at 11,000 WMT and 12% moisture gives **217,707.64**. |
| Stochastic, Haldia with synthetic tide opted in | Thermal coal, Handymax / Supramax | 10,000 WMT, 8% | 2025-09-01 → 2025-11-20 | Supramax +60 at **233,808.71** versus **520,960.00** immediate. Select only immediate and +30 to get **235,440.60** at +30. |

For rejection examples, rerun Haldia direct with Handymax alone and a 2026-12-04 delivery deadline, try 2026-12-09 for Dhamra onward, or use only Capesize for the stochastic Paradip example. Disable the Haldia synthetic tide option in its stochastic example to see the missing-tide explanation. In the dated Paradip direct reference, the total includes USD 901,600 freight, USD 18,400 handling and USD 500 port charges.

## File structure and responsibilities

The following 23 files form the standalone application. The similarly named Python files handle different stages of the same subject. The route handles HTTP, the schema checks input, and the service coordinates the engine. The existing Sprint 3 package remains a separate dependency.

```text
frontend/
  index.html, package.json, package-lock.json
  .gitignore, tsconfig.json, vite.config.ts
  src/
    dashboard3.tsx
    dashboards/VesselOptimization/
      VesselOptimizationDashboard.tsx, optimizationApi.ts, dashboard3.css
      OptimizationResults.tsx, TransportationExamples.tsx
      TransportationMap.tsx, portLocations.ts
backend/
  requirements.txt
  app/
    main.py, check_sprint3.py
    api/routes/vessel_optimization.py
    schemas/vessel_optimization.py
    services/
      vessel_optimization.py, stochastic_vessel.py
      transportation_example.py, vessel_baselines.py
```

| Backend file | Purpose |
|---|---|
| `backend/app/main.py` | Creates the FastAPI app, registers routing and validation, configures CORS and exposes health. |
| `backend/app/api/routes/vessel_optimization.py` | Exposes catalog and optimization endpoints and returns the application error envelope. |
| `backend/app/schemas/vessel_optimization.py` | Declares request fields, strict cargo and date inputs, candidate IDs and mode-specific rules. |
| `backend/app/services/vessel_optimization.py` | Builds the catalog, dispatches the three modes, prepares direct inputs and checks the result with the engine oracle. |
| `backend/app/services/transportation_example.py` | Loads authored coastal and transfer inputs, calls the Sprint 3 transportation evaluator and returns route legs and charges. |
| `backend/app/services/stochastic_vessel.py` | Configures read-only forecasts, screens candidate vessels and dates, builds joint scenarios and returns booking costs and risk. |
| `backend/app/services/vessel_baselines.py` | Builds comparable deterministic B0/B1 rows with savings, charge differences or an unavailable reason. |
| `backend/app/check_sprint3.py` | Verifies imports and SCIP availability. |
| `backend/requirements.txt` | Lists pinned backend dependencies using the existing Sprint 3 requirements as constraints. |

| Frontend file | Purpose |
|---|---|
| `frontend/index.html` | Hosts the root element and entry script. |
| `frontend/src/dashboard3.tsx` | Mounts the React dashboard and imports its styles. |
| `frontend/src/dashboards/VesselOptimization/VesselOptimizationDashboard.tsx` | Runs form, catalog and request state, clears stale results and coordinates the map and What-if panel. |
| `frontend/src/dashboards/VesselOptimization/optimizationApi.ts` | Defines frontend request and response types and implements API calls and error handling. |
| `frontend/src/dashboards/VesselOptimization/OptimizationResults.tsx` | Renders the recommendation, cost lines, risks, baselines, alternatives, rejection reasons and source details. |
| `frontend/src/dashboards/VesselOptimization/TransportationExamples.tsx` | Renders the available authored transportation examples and their context. |
| `frontend/src/dashboards/VesselOptimization/TransportationMap.tsx` | Draws markers and schematic legs and fits overview or detailed bounds. |
| `frontend/src/dashboards/VesselOptimization/portLocations.ts` | Supplies named coordinates for the reference origin, destinations and Dhamra. |
| `frontend/src/dashboards/VesselOptimization/dashboard3.css` | Defines layout, responsive styles, form styling and presentation of maps and comparisons. |
| `frontend/package.json` | Declares Node scripts and dependencies. |
| `frontend/package-lock.json` | Records resolved versions for repeatable installs. |
| `frontend/tsconfig.json` | Configures TypeScript checking and JSX. |
| `frontend/vite.config.ts` | Configures the React and Tailwind Vite plugins. |
| `frontend/.gitignore` | Excludes frontend dependencies, caches and generated bundles. |

Key existing engine and data entry points are `sprint3/optimization/optimization/solver.py` for selection, `sprint3/optimization/independent_verification/oracle.py` for verification, `sprint3/optimization/physical_feasibility/` for compatibility and quantity conversion, `sprint3/optimization/transportation_alternatives/` for tide or transfer evaluation, `sprint3/optimization/cost_and_uncertainty/` for costs and scenarios, `sprint3/optimization/supporting_modules/baseline.py` for comparison rules, and `sprint3/optimization/freight_forecasting/forecast_adapter.py` with `FreightForcasting/freight_data.py` for frozen forecasts. `sprint3/validation/deterministic_demo.py` and `sprint3/tests/transfer_fixtures.py` supply existing demonstration inputs. Keep these engine and fixture files intact for standalone runs and shared integration.

## Verification

Phase 20A passed **85 HTTP checks** covering 32 priced results with independent oracle agreement, 16 infeasible results, 21 missing-data results, 13 expected validation errors and three expected retired-route 404s. It checked all 12 database forecast combinations at +30 and +60, including the four physically rejected Capesize combinations. A controlled database failure and incomplete snapshot confirmed clear errors, no CSV fallback and independent deterministic execution.

Chrome passed 26 production-build desktop/mobile requests, two controlled-outage requests and one mobile development smoke request. Coverage included automatic berth display, equivalent weight bases, maps, What-if, validation and stale responses. TypeScript and the Vite build passed. A fresh backend environment passed dependency installation, `pip check`, Sprint 3 imports, SCIP and Uvicorn startup. A clean frontend install and Vite startup also passed after sandbox child-process restrictions were resolved in the verification environment.

The Sprint 3 offline regression passed **170 tests**, with two tests deselected and three existing SWIG deprecation warnings. The offline run excluded `sprint3/tests/test_published_forecast_adapter.py` and deselected `test_replay_preserves_recorded_availability_and_research_status` and `test_supplied_snapshots_end_to_end` because they depend on separate infrastructure or data setup. The targeted PostgreSQL forecast checks remain separate. The original 436 protected file hashes matched.

## Troubleshooting

| Symptom | Check |
|---|---|
| The catalog is unavailable | Open `http://127.0.0.1:8000/health`, check Uvicorn, and verify the frontend API URL and CORS origin. The backend must start from the repository root so it can import Sprint 3. |
| Freight data is unavailable for future booking | Check `FREIGHTIQ_FORECAST_DATABASE_URL`, read permissions on the authorized endpoint and completeness of the 12-series snapshot. The local restore uses port 5433. A successful health check only confirms the API process. |
| A forecast exists but the candidate was rejected | Read the physical and schedule reason. The four Capesize forecasts, for example, do not qualify those vessels at the synthetic Paradip or Visakhapatnam berth. |
| Haldia has no price or schedule | Use the exact mode, commodity and dates in the demo table. For historical stochastic Haldia, select the synthetic tide option if it is appropriate for the demonstration. |
| The result is missing a cost | Check whether it says infeasible or insufficient data. Verify the dates, vessel set and transportation context. No price is produced for an invalid candidate set or incomplete quote. |
| The map background is blank | Check network access to the basemap provider. The app retains the schematic markers and returned legs. |
| SCIP or a runtime import is unavailable | Start with the verified environment and requirements, then run `backend.app.check_sprint3` to identify missing runtime dependencies. |

## Limits and team integration

The dashboard uses supplied demonstration records. Operational berth and vessel availability, verified rates, coastal distances, voyage dates, loading schedules, tides and transfer services must be established before broadening the evaluated scope. Multiple berths, expanded transportation routes, live weather and closures, stochastic B0/B1 and additional What-if parameters remain future work. Frozen forecasts cover the supplied research date and series. Hay Point is reference context wherever the recommendation has no verified sailing track.

Publish this standalone implementation on `feature/dashboard-3-vessel-optimization` as its own GitHub branch after the final review and approval. Shared Sprint 4 integration is separate. The team will need to wire the existing `/vessel-optimization` route to the real dashboard, reconcile its styles and dependencies, mount the vessel optimization router under the shared API prefix without duplicating it, and reconcile health, error handling, CORS and environment configuration. Use the shared application's authorized read-only forecast configuration and preserve Sprint 3 assets and import paths. Rerun the three workflows, forecast failure checks, mobile layout and maps in the shared application before accepting integration.
