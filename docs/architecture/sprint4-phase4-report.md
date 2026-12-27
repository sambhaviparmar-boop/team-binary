# Sprint 4 Dashboard 1 — Phase 4 Final Closure Report

**Date:** `2026-12-27`  
**Workspace:** `D:\FreightIQ-Learning`  
**Branch:** `chore/application-folder-structure` (base commit `057ed5933ef0e6264136901c9b0a21ac5c7170df`)  
**Scope:** Dashboard 1 — Executive Overview ONLY (Advanced Plotly Analytics). Original Phases 5–8 (LightGBM forecasting integration, optimization/savings, reports/alerts/QA, deployment) remain **not started / not authorized**.

---

## 1. Requirement Acceptance Matrix

| # | Phase 4 Requirement | Status | Verification Evidence |
|---|---|---|---|
| 1 | Daily, weekly & monthly freight trends (`USD/DMT`) | Accepted | Backend `granularity=day\|week\|month` (Monday weeks) + `TrendAnalytics.tsx` |
| 2 | Observation counts, coverage & missing-data handling | Accepted | Bucket counts, `start`–`end`, `days`, `connectgaps: false` gap breaks |
| 3 | Like-for-like port comparison (Paradip, Haldia, Visakhapatnam) | Accepted | `CohortComparison.tsx` + backend `cohorts` w/ `dates_key`, `origin_port`, `cargo_tonnes` |
| 4 | Vessel & commodity analytics (supported intersections) | Accepted | Cascading filters, `UNSUPPORTED_SCENARIO` 422, click-to-filter |
| 5 | Matched & unmatched cohort disclosure | Accepted | `peers()`, `Matched only` toggle, `Unmatched` labels, unknown cargo never matches |
| 6 | % changes, rolling mean, volatility & trend direction | Accepted | `indicators()` over consecutive calendar days only (7-day mean, 7-return sample stddev) |
| 7 | BDI/BPI comparisons only where verified fields exist | Accepted | Day-deduplicated; conflicts rejected (`502`); hidden in `rolling_research`; indexed compare guarded |
| 8 | Synthetic research vs. real market distinction | Accepted | Explicit classification, stale & archived banners, `operational_ready: false` |
| 9 | Accessible Plotly zoom, pan, reset & hover | Accepted | `Zoom in/out`, `Pan earlier/later`, `Reset chart`, `plotly_relayout` sync & listener cleanup |
| 10 | Cross-filtering & cascading filters | Accepted | Route → Vessel → Commodity + cohort row selection + `Apply`/`Reset` |
| 11 | Loading, empty & error states | Accepted | Verified across `ExecutiveOverview.test.tsx`, `RollingResearchOverview.test.tsx`, empty export guard |
| 12 | Responsive layouts, chart descriptions & accessible tables | Accepted (AT pending) | `role="img"`, lazy `<details>` tables w/ captions & scoped headers; NVDA pending |
| 13 | Navy/teal design & accessibility improvements preserved | Accepted | Contrast `#586b7f`, focus `#087f82` unchanged |
| 14 | Historical PG, Historical CSV & Latest Research compatibility | Accepted | Live API tests + opt-in live frontend test + manual Chromium acceptance |
| 15 | No silent source substitution or unlabeled mixing | Accepted | `automatic_fallback: false`; explicit source selector |
| 16 | Filtered CSV export w/ classification, units & formula neutralization | Accepted | `csv()` quotes & prefixes leading `=`, `+`, `@`, `-`, `\t`, `\r`, `\n` |
| 17 | Plotly bundle analysis & justified optimization | Accepted | `plotly-basic` isolated (`1,159.94 kB` / `387.24 kB` gzip); `ResearchChart` lazy (`4.98 kB`) |
| 18 | Final Phase 4 report & local checkpoint allowlist | Accepted | This report; `56` `REVIEW` + `14` `EXCLUDE` paths remain withheld |

---

## 2. Architecture & API Contract Additions

- **`GET /api/v1/dashboard/overview/trends`:**
  - `granularity`: `"day" | "week" | "month"` (Monday-start weeks via `W-SUN`).
  - `TrendPoint`: optional `bdi_proxy` and `bpi_proxy` (day-deduplicated; conflicting same-day proxy values return HTTP `502` `DATA_VALIDATION_FAILED`).
  - `TrendsResponse.cohorts`: **required** array of `Cohort` objects (`cargo_tonnes`, `start`, `end`, `observation_count`, `average_rate`, `minimum`, `maximum`, `dates_key`).
- **`backend/app/database/freight_repository.py`:** `_parse_cargo_tonnes()` extracts `raw_payload.cargo_quantity_tonnes` safely; missing, malformed JSON, null, boolean, non-finite, or non-positive values remain `None` (never fabricated `0`).
- **`frontend/src/dashboards/ExecutiveOverview/overviewApi.ts`:** Requires `cohorts` array (`Array.isArray`), validates finite positive `cargo_tonnes` (or `null`), accepts valid empty `[]`, and rejects missing/malformed `cohorts` with a visible API compatibility error.
- **`GET /api/health`:** Confirmed intentionally liveness-only (`status="ok"`, `data_status="not_connected"`, `operational_ready=false`). No changes made.

---

## 3. Analytics Methodology

- **Weighted aggregation (`aggregate`):** Freight rates are weighted by observation count (`sum(rate * count) / sum(count)`). BDI/BPI proxies are averaged equally across observed calendar days (one vote per day); missing day yields `null` proxy for the bucket.
- **Consecutive-day indicators (`indicators`):** Requires a single selected scenario. Gaps in calendar days reset the window. Computes daily % change (`rising`/`falling`/`flat`), 7-day simple mean, and 7-return sample standard deviation (`n - 1` denominator, unannualized).
- **Matched cohorts (`peers`):** Peers must match `origin_port`, non-null `cargo_tonnes`, `dates_key` (SHA-256 of exact sorted observation dates), plus all fixed non-compared dimensions. Unknown `cargo_tonnes` never qualifies as a match.
- **Indexed comparison:** `100 * value / first_bucket_value` (first bucket = `100`), enabled only when all buckets have finite positive freight, BDI, and BPI values. Hidden in `rolling_research` mode.
- **CSV export (`csv` / `downloadCsv`):** Includes `source`, `classification`, `unit` (`USD/DMT`), quotes all cells, neutralizes formula prefixes, and disables export when `points` is empty.
- **Chart navigation (`Plot.tsx`):** `Zoom in`, `Zoom out`, `Pan earlier`, `Pan later`, `Reset chart` with boundary clamping (`dateBounds`, `clampRange`, `computeNavigationRange`), automatic reset on dataset/layout/bounds changes, and `plotly_relayout` listener synchronization (`parseRelayoutRange`) with clean teardown and zero recursive relayout calls.

---

## 4. Verification Summary

- **Backend regression (accepted, unchanged backend code since Phase 5.1):**
  - Initial full run: `46 passed`, `1` pre-existing ACL setup error on `D:\Temp\pytest-of-DELL` (`test_source_verification_allows_line_endings_but_rejects_changed_code`).
  - Isolated `--basetemp` rerun (`test_research_repository.py`): `3/3` passed.
  - Effective total: **47 / 47 unique backend tests passed** (1 existing Starlette/AnyIO deprecation warning).
- **Frontend final regression & build:** See final closure run recorded alongside this report (all Vitest suites incl. `FREIGHTIQ_FRONTEND_LIVE_TEST=1`, `selectors.test.mjs`, `tsc --noEmit`, `vite build`).
- **Manual Chromium acceptance (user-confirmed):** All **14 manual verification categories passed** after restarting the stale FastAPI preview (new PID `2216`). *(Recorded as user-confirmed manual browser evidence, not automated browser verification.)*
- **Bundle sizes (Vite `8.4.6`):**
  - `dist/assets/index-*.js`: `271.12 kB` (gzip `82.62 kB`) — no Plotly inside
  - `dist/assets/ResearchChart-*.js`: `4.98 kB` (gzip `2.21 kB`) — lazy loaded
  - `dist/assets/plotly-basic-*.js`: `1,159.94 kB` (gzip `387.24 kB`) — isolated `plotly.js-basic-dist-min` chunk (inherent `> 500 kB` advisory retained, not suppressed)

---

## 5. Known Limitations & Remaining Non-Blocking Items

1. Manual NVDA screen-reader walkthrough remains pending (NVDA not installed).
2. Off-screen Plotly tester SVG (`js-plotly-tester`) remains deferred until screen-reader impact is verified.
3. Research pipeline remains `STALE` / `archived` (`2026-12-25` origin, `4,296` obs through `2026-12-24`); schedulers remain stopped.
4. `D:\Temp\pytest-of-DELL` ACL blocks default `tmp_path` in pytest; pass `--basetemp` to an isolated folder.
5. Vite `> 500 kB` advisory for `plotly-basic` remains documented and un-suppressed.
6. Two external `.env.research-*` files remain unreadable by this account (never accessed).

---

## 6. Proposed Phase 4 Local Git Checkpoint Allowlist (Not Staged / Not Committed)

Include (Dashboard 1 Phase 4 code & tests only — keep `56` `REVIEW` and `14` `EXCLUDE` paths withheld):

- `backend/app/database/freight_repository.py`
- `backend/app/schemas/overview.py`
- `backend/app/services/overview.py`
- `backend/tests/test_overview.py`
- `frontend/src/components/Plot.tsx`
- `frontend/src/components/Plot.test.tsx`
- `frontend/src/dashboards/ExecutiveOverview/CohortComparison.tsx`
- `frontend/src/dashboards/ExecutiveOverview/ExecutiveOverview.test.tsx`
- `frontend/src/dashboards/ExecutiveOverview/ExecutiveOverview.tsx`
- `frontend/src/dashboards/ExecutiveOverview/ResearchChart.tsx`
- `frontend/src/dashboards/ExecutiveOverview/RollingResearchOverview.tsx`
- `frontend/src/dashboards/ExecutiveOverview/TrendAnalytics.tsx`
- `frontend/src/dashboards/ExecutiveOverview/analytics.test.tsx`
- `frontend/src/dashboards/ExecutiveOverview/analytics.ts`
- `frontend/src/dashboards/ExecutiveOverview/executive-overview.css`
- `frontend/src/dashboards/ExecutiveOverview/overviewApi.ts`
- `frontend/src/types/plotly.d.ts`
- `frontend/vite.config.ts`
- `docs/architecture/sprint4-phase4-report.md` *(for separate review/approval if including docs)*

*(Commit, push, and merge remain strictly pending explicit user approval.)*
