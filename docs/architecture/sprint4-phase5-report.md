# Phase 5 acceptance preparation

Final regression correction passed. Closure is ready for owner approval. The user confirmed all 12 manual browser acceptance categories. This is user-confirmed evidence.

Historical PostgreSQL and explicit CSV forecasts passed Stage C for both horizons and all 12 scenarios. All 72 quantiles were identical, maximum absolute difference zero. Full 21,912-row dashboard snapshots and input/model/calibration checksums matched. Origin 2026-01-01 uses cutoff 2025-12-31 and targets 2026-01-31 or 2026-03-02. Archived rolling research remained ready, verified and archived.

## Defect closure

Frontend checks exact route/vessel/commodity before overlaying a forecast. The bridge was removed, retaining a target marker with discrete Q10–Q90 error bars. Response validation enforces source, requested scenario filters, horizon and exact date arithmetic. Cancellation and timeouts reject late results. Benchmark origin bounds are explicitly labelled. Phase 4 navigation and research behavior remain in scope of existing regressions.

## Final execution evidence

The final backend rerun with an isolated pytest base returned 58 passed in 34.99 seconds, 58 unique tests. Frontend suite returned 40 passed, no skips, including live research. TypeScript and production build passed. Total 98 unique suite tests, all passed, using the latest backend run and the previously completed 40-test frontend run. The earlier failure was test_foundation.py::test_openapi_documents_the_foundation_and_read_only_overview_routes. Its exact route allowlist omits the newly registered /api/v1/dashboard/overview/forecasts endpoint. The exact forecast GET path was added to that allowlist. The equality assertion and unrelated routes remain unchanged. Existing AnyIO deprecation and Plotly bundle-size warnings remain.

The existing server-side capture method completed within its bounded read-only timeout. All ten historical public-table fingerprints match the December 25 preflight evidence and also match fresh before/after captures surrounding the final suite. This resolves historical verification without relying on the interrupted Stage C client query.

Five research-schema table fingerprints matched between fresh captures. Their first capture occurred during the final suite, so they establish only that later comparison interval. There is no complete pre-suite or retrospective research-table proof from this run. Archived retrieval and the live read-only integration test passed. Model SHA matched the frozen pin; the calibration artifact matched its frozen SHA pin.

## Scope and review

Whitespace check passed. Pattern review covered proposed text files. A credential-bearing URI in the backend forecast test is an intentional synthetic error fixture. No confirmed production secret was found by this limited review. Exact comparisons against inaccessible external configuration remain unavailable. No staging or commit occurred. Existing withheld files stay outside the proposal.

The proposed scope includes the existing Phase 5 dependency-manifest edits for review only. No dependency installation or alteration was performed during final verification.

## Future work

Phase 8 is reserved for a manual one-command deterministic research catch-up workflow across team laptops, covering backfill, forecasting and synchronization. It was not implemented here.

Proposed commit message after owner approval:

feat: integrate Dashboard 1 historical forecasts and validate scenario overlays

## Exact proposed staging allowlist

- backend/app/main.py
- backend/requirements-lock.txt
- backend/requirements.txt
- frontend/src/dashboards/ExecutiveOverview/ExecutiveOverview.test.tsx
- frontend/src/dashboards/ExecutiveOverview/ExecutiveOverview.tsx
- frontend/src/dashboards/ExecutiveOverview/ResearchChart.tsx
- frontend/src/dashboards/ExecutiveOverview/TrendAnalytics.tsx
- frontend/src/dashboards/ExecutiveOverview/executive-overview.css
- frontend/src/dashboards/ExecutiveOverview/overviewApi.ts
- backend/app/api/routes/forecast.py
- backend/app/schemas/forecast.py
- backend/app/services/forecast.py
- backend/tests/test_forecast.py
- backend/tests/test_foundation.py
- frontend/src/dashboards/ExecutiveOverview/ForecastSnapshot.test.tsx
- frontend/src/dashboards/ExecutiveOverview/ForecastSnapshot.tsx
- frontend/src/dashboards/ExecutiveOverview/useHistoricalForecast.test.tsx
- frontend/src/dashboards/ExecutiveOverview/useHistoricalForecast.ts
- docs/architecture/sprint4-phase5-report.md

## Exact withheld inventory

- backend/README.md
- frontend/README.md
- backend/scripts/audit_existing_research.py
- backend/scripts/capture_existing_database.py
- backend/scripts/configure_live_database.py
- backend/scripts/sql/phase31_dashboard_readonly.sql
- backend/scripts/verify_live_api.py
- backend/scripts/verify_live_privileges.py
- backend/scripts/verify_overview.py
- backend/scripts/verify_phase32_api.py
- docs/architecture/phase2-screenshots/desktop-full-1440.png
- docs/architecture/phase2-screenshots/desktop-overview.png
- docs/architecture/phase2-screenshots/disconnected-state.png
- docs/architecture/phase2-screenshots/tablet-full-768.png
- docs/architecture/phase2-screenshots/tablet-overview-768x1024.png
- docs/architecture/phase2-screenshots/tablet-ports-and-activity.png
- docs/architecture/phase3-evidence/database-final-status.json
- docs/architecture/phase3-evidence/source-and-api-audit.json
- docs/architecture/phase3-evidence/source-audit.json
- docs/architecture/phase3-screenshots/csv-kpis-and-trend.png
- docs/architecture/phase3-screenshots/desktop-full-1440.png
- docs/architecture/phase3-screenshots/haldia-filtered-history.png
- docs/architecture/phase3-screenshots/postgresql-unavailable.png
- docs/architecture/phase3-screenshots/tablet-full-768.png
- docs/architecture/phase31-evidence/backend-tests.xml
- docs/architecture/phase31-evidence/data-preservation.json
- docs/architecture/phase31-evidence/database-after.json
- docs/architecture/phase31-evidence/database-before.json
- docs/architecture/phase31-evidence/file-scope.json
- docs/architecture/phase31-evidence/infrastructure.json
- docs/architecture/phase31-evidence/least-privilege-verification.json
- docs/architecture/phase31-evidence/live-api-acceptance-final.json
- docs/architecture/phase31-evidence/live-api-acceptance.json
- docs/architecture/phase31-evidence/local-configuration-security.json
- docs/architecture/phase31-evidence/local-preview-verification.json
- docs/architecture/phase31-evidence/public-privileges-before.json
- docs/architecture/phase31-evidence/query-planning-check.json
- docs/architecture/phase31-evidence/verification-summary.json
- docs/architecture/phase32-evidence/backend-tests.xml
- docs/architecture/phase32-evidence/data-preservation.json
- docs/architecture/phase32-evidence/file-scope.json
- docs/architecture/phase32-evidence/historical-after.json
- docs/architecture/phase32-evidence/http-acceptance.json
- docs/architecture/phase32-evidence/isolation-verification.json
- docs/architecture/phase32-evidence/research-after.json
- docs/architecture/phase32-evidence/research-before.json
- docs/architecture/phase32-evidence/security-verification.json
- docs/architecture/phase32-evidence/verification-summary.json
- docs/architecture/phase32-evidence/windows-scheduler-audit.json
- docs/architecture/phase33-evidence/backend-preflight-tests.xml
- docs/architecture/phase33-evidence/containers.json
- docs/architecture/phase33-evidence/historical-preflight.json
- docs/architecture/phase33-evidence/host-and-schedulers.json
- docs/architecture/phase33-evidence/recovery-preflight.json
- docs/architecture/phase33-evidence/research-preflight.json
- docs/architecture/phase33-stage3-screenshots-20261227/historical-desktop.png
- docs/architecture/phase33-stage3-screenshots-20261227/historical-mobile.png
- docs/architecture/phase33-stage3-screenshots-20261227/historical-tablet.png
- docs/architecture/phase33-stage3-screenshots-20261227/research-desktop.png
- docs/architecture/phase33-stage3-screenshots-20261227/research-mobile.png
- docs/architecture/phase33-stage3-screenshots-20261227/research-tablet.png
- docs/architecture/phase4-screenshots/historical-desktop.png
- docs/architecture/phase4-screenshots/historical-mobile.png
- docs/architecture/phase4-screenshots/historical-tablet.png
- docs/architecture/phase4-screenshots/research-desktop.png
- docs/architecture/phase4-screenshots/research-mobile.png
- docs/architecture/phase4-screenshots/research-tablet.png
- docs/architecture/sprint4-phase1-architecture.md
- docs/architecture/sprint4-phase1-report.md
- docs/architecture/sprint4-phase2-report.md
- docs/architecture/sprint4-phase3-api.md
- docs/architecture/sprint4-phase3-report.md
- docs/architecture/sprint4-phase31-report.md
- docs/architecture/sprint4-phase32-api.md
- docs/architecture/sprint4-phase32-report.md
- docs/architecture/sprint4-phase33-stage3-report.md

Dashboard preview is http://127.0.0.1:5173/#/executive-overview. The owner accepted the research fingerprint timing limitation. It does not establish full-period research immutability. The corrected route-contract test passed. Closure awaits explicit staging/commit approval. No Phase 6 work was performed.

Final correction verification confirmed frozen model and calibration SHA pins, an empty index and unchanged contents for every other pre-existing changed/untracked file. The 19-path proposed allowlist leaves 76 existing paths withheld. Whitespace checks passed. Only the route test and this report changed in this correction.
