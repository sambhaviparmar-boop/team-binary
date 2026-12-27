# Executive Overview — Phase 3 historical integration

Default source: PostgreSQL. Configure an existing authorized read-only
`DATABASE_URL` in the backend environment or repository-root `.env`.
No database is started, provisioned or changed by this feature.

Local page: http://127.0.0.1:5173/#/executive-overview

Explicit validated research CSV fallback (when database access is blocked):
http://127.0.0.1:5173/?source=research_csv#/executive-overview

The fallback is also selectable in the page, with its source and limitations
visible. PostgreSQL failures never silently return CSV data. The historical
API uses the original Sprint 2 read-only and checksummed-CSV interfaces.

`overviewApi.ts` contains typed transport records, runtime response checks and
source/revision consistency validation. `useHistoricalOverview.ts` handles
cancellation, timeout, request identity, loading, empty and error states.
`ExecutiveOverview.tsx` composes the page and dependent scenario selectors.
`ResearchChart.tsx` renders monthly synthetic historical means through the
unchanged shared Plotly wrapper.

Filters are staged until Apply filters. Route changes clear vessel/commodity;
vessel changes clear commodity. API validation checks complete scenario keys.
Blank dates request all available history. Old results are hidden while loading;
only labels from the same-source option registry can remain during refresh.

No production path imports `fixtures.ts` or `selectors.ts`. Those Phase 2 UI
preview records/tests remain preserved as prior work. Forecast, optimization,
savings and recommendations are Not Available; no model or solver is invoked.

From `frontend/`:

```powershell
npm test
npm run build
node --test src/dashboards/ExecutiveOverview/selectors.test.mjs
```

The first command runs API-driven React interaction tests in jsdom. The last
command checks the preserved Phase 2 fixture selectors separately. Vitest's
configuration limits discovery to `.test.tsx` files to avoid mixing test runners.

See [API documentation](../../../../docs/architecture/sprint4-phase3-api.md) and
the [Phase 3 report](../../../../docs/architecture/sprint4-phase3-report.md) for
source verification, real KPI calculations, timings, screenshots and blockers.

Phase 3.2 adds `RollingResearchOverview.tsx` and a separate `researchApi.ts`
contract. It never widens the historical API's source enum or merges its records.
The selector unmounts the previous source view; pending/failed/empty requests do
not retain prior KPI or chart values. Published quantiles are shown only when
authenticated seals and the read-only DB projection agree. Older publications
are visibly archived and unavailable for current-day planning. Late catch-up
publications remain ineligible on their original decision day.

The research page shows a recent daily mean trend, exact supported scenario
intersections, UTC decision cutoff, observation coverage, publication availability,
model identifier, scheduler status and verified synchronization timestamps. It
never derives a next execution merely from a configured cron schedule. Detailed
forecasting controls and infrastructure diagnostics remain outside this dashboard.
See the [Phase 3.2 contract](../../../../docs/architecture/sprint4-phase32-api.md)
and [report](../../../../docs/architecture/sprint4-phase32-report.md).
