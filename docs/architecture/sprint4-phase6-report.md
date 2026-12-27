# Phase 6 final regression and closure preparation

Closure recommendation is PASS with documented limitations and explicit commit approval pending. No staging or commit was performed.

## Implementation

Dashboard 1 now has a research-only Paradip direct-shipping optimization API and frontend panel. It reuses the versioned promoted deterministic fixture family, scenario Q50 freight substitution, Sprint 3 SCIP solver and independent oracle. Non-freight charges and physical constraints retain their original values. Q10/Q90 remain uncertainty metadata. B0/B1 savings stay null because the original baseline scope is incomparable.

The backend validates sources, cargo basis/moisture, scenario and dates, archived publication availability, and configuration integrity. It bounds concurrent requests at two and imposes a 15-second solver-process deadline. Recommendations require oracle agreement. Optimization validation 422 responses preserve the default payload and add no-store headers through a route-local wrapper.

The frontend supports Run, Reset and Cancel, clears stale results, checks response provenance, arithmetic totals and selected-candidate membership, and presents cost/rejection tables and source/configuration evidence. It preserves microsecond archived planning timestamps. Only Paradip scenarios are admitted. No Dashboards 2–4 or Sprint 3 algorithms were changed.

## Final execution evidence

| Suite | Final evidence |
| --- | --- |
| Complete backend | 80 passed in 142.01 seconds, isolated pytest directory |
| Existing Sprint 3 solver/oracle files | 37 passed in 44.34 seconds, isolated pytest directory |
| Complete frontend | 44 passed and 2 timed out in the initial concurrent run, 46 unique tests |
| Focused rerun of those two frontend cases | Both passed in 5.25 seconds with existing 5-second limits and unchanged assertions |
| TypeScript and production build | Passed; Plotly bundle-size advisory remains |
| Unique test total | 163 distinct tests have passing evidence; two frontend cases also have recorded initial failures |

The timed-out cases were ExecutiveOverview.test.tsx tests “defaults to PostgreSQL and requires explicit fallback before displaying CSV values” and “submits date and full scenario filters and refreshes KPI and chart together”. The rerun does not establish a confirmed cause or permanent resolution of test timing variability. The initial full frontend invocation was not clean.

Existing targeted acceptance verifies cost completeness, source isolation, solver/oracle agreement, infeasibility, deadlines, cancellation and unavailable savings. Stage C live evidence established exact PostgreSQL/CSV optimization parity at both horizons, independent cost arithmetic, and an eligible archived replay. Latest regression tests exercise these contracts. Those live acceptance calls were not redundantly repeated.

## Manual and browser evidence

The user confirmed all 12 manual acceptance categories, including source parity, cost arithmetic, cancellation, stale-response handling, input rejection, infeasibility, unsupported routes, archived replay, savings warnings, keyboard access and mobile layout. This is user-confirmed evidence.

An intermittent INVALID_RESPONSE was observed during manual testing and later stopped reproducing. Its root cause is unconfirmed. No permanent fix is claimed. Reproduction with the exact source, planning time, filters and sanitized response validation details remains a follow-up if it recurs.

Prior automated Chromium checks captured historical and archived research recommendations at desktop 1440, tablet 768 and mobile 390 px, with zero captured console errors and no page-level horizontal overflow. The six phase63 screenshots remain outside the proposed commit allowlist. Human screen-reader testing and the previously deferred Plotly helper SVG impact remain open.

## Integrity and scope review

Fresh read-only snapshots bracketed the final suites. All ten historical public-table fingerprints and all five research-schema table fingerprints matched before and after. Role flags, role memberships and public/research table ACL hashes matched in both databases. Read-only transaction settings were verified. This establishes the measured comparison interval; it is not full-period research immutability or an exhaustive audit of every possible database permission surface.

Frozen model/calibration SHA-256 pins and the promoted configuration manifest/file hashes verified. All 76 previously withheld path contents match the approved inventory. The original Sprint 3 source/configuration hashes were also covered by source-equivalence regression tests. No dependency installation was performed during closure preparation.

Changed-path review found only the Phase 6 backend/frontend/configuration/tests and approved runtime manifest additions. Pattern scanning of all 23 implementation candidate files found no credential indicators or machine-specific absolute paths. This is a bounded text review, not complete credential verification against inaccessible external configuration. The local report is reviewed separately. Whitespace checks passed, with Git line-ending notices for existing withheld README changes. The index remains empty.

## Commit proposal

Suggested message:

feat: integrate research-only Dashboard 1 optimization

Exact proposed allowlist (24 paths):

- backend/app/main.py
- backend/requirements-lock.txt
- backend/requirements.txt
- backend/tests/test_foundation.py
- frontend/src/dashboards/ExecutiveOverview/ExecutiveOverview.test.tsx
- frontend/src/dashboards/ExecutiveOverview/ExecutiveOverview.tsx
- frontend/src/dashboards/ExecutiveOverview/RollingResearchOverview.tsx
- frontend/src/dashboards/ExecutiveOverview/executive-overview.css
- backend/app/api/routes/optimization.py
- backend/app/schemas/optimization.py
- backend/app/services/optimization.py
- backend/app/services/optimization_research.py
- backend/config/optimization_research/v1/manifest.json
- backend/config/optimization_research/v1/port_berth_constraints.toml
- backend/config/optimization_research/v1/schedule.json
- backend/config/optimization_research/v1/vessel_specs.toml
- backend/tests/test_optimization.py
- backend/tests/test_optimization_cache.py
- backend/tests/test_optimization_research.py
- frontend/src/dashboards/ExecutiveOverview/OptimizationPanel.test.tsx
- frontend/src/dashboards/ExecutiveOverview/OptimizationPanel.tsx
- frontend/src/dashboards/ExecutiveOverview/optimizationApi.ts
- frontend/src/dashboards/ExecutiveOverview/useOptimization.ts
- docs/architecture/sprint4-phase6-report.md

## Withheld inventory

All 76 previously withheld paths stay excluded. Six new screenshots are also excluded, for 82 withheld paths in this proposal.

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
- docs/architecture/phase63-screenshots/historical-desktop.png
- docs/architecture/phase63-screenshots/historical-mobile.png
- docs/architecture/phase63-screenshots/historical-tablet.png
- docs/architecture/phase63-screenshots/research-desktop.png
- docs/architecture/phase63-screenshots/research-mobile.png
- docs/architecture/phase63-screenshots/research-tablet.png

## Limitations and next approval

Savings comparability remains unavailable. All data and optimization results remain synthetic research-only with operational_ready=false. Archived use is retrospective replay. Test timing variability and the unconfirmed INVALID_RESPONSE observation remain documented. Phase 8 manual catch-up remains deferred. No Phase 7 work was started. Await explicit approval for any staging or commit.
