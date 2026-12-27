import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { allHistoricalFilters } from './overviewApi'
import type { ForecastHorizon, HistoricalFilterOptions, HistoricalFilters, HistoricalSource } from './overviewApi'
import { useHistoricalOverview } from './useHistoricalOverview'
import { useHistoricalForecast } from './useHistoricalForecast'
import { ForecastSnapshot } from './ForecastSnapshot'
import { RollingResearchOverview } from './RollingResearchOverview'
import type { OverviewSource } from './researchApi'
import './executive-overview.css'

import { TrendAnalytics } from './TrendAnalytics'
import { CohortComparison } from './CohortComparison'
const integer = (value: number | undefined) => value === undefined ? '—' : value.toLocaleString('en-US')
const label = (value: string) => value.replaceAll('_', ' ')
function initialSource(): OverviewSource {
  const value = new URLSearchParams(window.location.search).get('source')
  return value === 'research_csv' || value === 'rolling_research' ? value : 'postgresql'
}
function Panel({ title, subtitle, children, action, className = '' }: { title: string; subtitle?: string; children: ReactNode; action?: ReactNode; className?: string }) {
  return <section className={`eo-panel ${className}`}><header className="eo-panel-head"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>{children}</section>
}
function Unavailable({ children }: { children: ReactNode }) {
  return <div className="eo-inline-empty"><strong>Not Available</strong><small>{children}</small></div>
}
function matchingOptions(registry: HistoricalFilterOptions | null, filters: HistoricalFilters) {
  const routeScenarios = (registry?.scenarios ?? []).filter(row => filters.route === 'all' || row.route_id === filters.route)
  return {
    vessels: [...new Set(routeScenarios.map(row => row.vessel_class))].sort(),
    commodities: [...new Set(routeScenarios.filter(row => filters.vessel === 'all' || row.vessel_class === filters.vessel).map(row => row.commodity))].sort(),
  }
}

export default function ExecutiveOverview() {
  const [source, setSource] = useState<OverviewSource>(initialSource)
  return source === 'rolling_research' ? <RollingResearchOverview onSourceChange={setSource} /> : <HistoricalOverview source={source} onSourceChange={setSource} />
}

function HistoricalOverview({ source, onSourceChange }: { source: HistoricalSource; onSourceChange: (source: OverviewSource) => void }) {
  const [draft, setDraft] = useState<HistoricalFilters>(allHistoricalFilters)
  const [applied, setApplied] = useState<HistoricalFilters>(allHistoricalFilters)
  const [refresh, setRefresh] = useState(0)
  const [inspected, setInspected] = useState(false)
  const [fcHorizonDraft, setFcHorizonDraft] = useState<ForecastHorizon>(30)
  const [fcOriginDraft, setFcOriginDraft] = useState('')
  const [fcParams, setFcParams] = useState<{ horizon: ForecastHorizon; origin: string }>({ horizon: 30, origin: '' })
  const [fcRefresh, setFcRefresh] = useState(0)
  const [selectedForecastId, setSelectedForecastId] = useState('')
  const state = useHistoricalOverview(source, applied, refresh)
  const fcState = useHistoricalForecast(
    { source, horizon: fcParams.horizon, origin: fcParams.origin, route: applied.route, vessel: applied.vessel, commodity: applied.commodity },
    fcRefresh + refresh,
    true,
  )
  const activeForecast = useMemo(() => {
    const rows = fcState.data?.forecasts ?? []
    return rows.find(r => r.forecast_id === selectedForecastId) ?? rows[0] ?? null
  }, [fcState.data, selectedForecastId])
  const registry = state.options
  const overview = state.data?.overview
  const kpis = overview?.kpis
  const provenance = overview?.provenance
  const ready = state.status === 'ready'
  const invalidDates = !!draft.start && !!draft.end && draft.start > draft.end
  const options = matchingOptions(registry, draft)
  const trend = useMemo(() => state.data?.trends.points.map(row => ({ date: row.date, rate: row.average_freight_rate, count: row.observation_count, bdi: row.bdi_proxy, bpi: row.bpi_proxy })) ?? [], [state.data])
  const selectedRoutes = useMemo(() => [...new Map((overview?.selected_scenarios ?? []).map(row => [row.route_id, row])).values()], [overview])
  function reset() { setDraft(allHistoricalFilters); setApplied(allHistoricalFilters); setRefresh(value => value + 1) }
  function chooseSource(value: OverviewSource) { onSourceChange(value); setDraft(allHistoricalFilters); setApplied(allHistoricalFilters) }
  function update(key: keyof HistoricalFilters, value: string) {
    setDraft(previous => ({ ...previous, [key]: value, ...(key === 'route' ? { vessel: 'all', commodity: 'all' } : key === 'vessel' ? { commodity: 'all' } : {}) }))
  }
  const sourceName = source === 'postgresql' ? 'PostgreSQL · read only' : 'Validated research CSV · explicit fallback'
  return <div className="eo-page">
    <header className="eo-heading">
      <div><p className="fiq-eyebrow">FREIGHT INTELLIGENCE / DASHBOARD 01</p><h1>Executive Overview</h1><p className="eo-description">Historical freight intelligence, with its evidence in view.</p></div>
      <div className="eo-heading-actions"><div className="eo-asof">Source read at<time dateTime={provenance?.read_at_utc}>{provenance ? new Date(provenance.read_at_utc).toLocaleString('en-GB', { timeZone: 'UTC' }) + ' UTC' : 'Not available'}</time></div><a className="fiq-button primary" href="#/vessel-optimization">Explore What-If ↗</a></div>
    </header>
    <aside className="eo-research" aria-label="Research provenance"><span className="eo-research-symbol" aria-hidden="true">i</span><div><strong>Synthetic historical benchmark</strong><p>Actual stored research observations, not observed market freight. {source === 'research_csv' ? 'Explicit validated CSV fallback; the local database is unverified.' : 'PostgreSQL is queried read only; no automatic CSV substitution.'} No commercial savings or operational approval.</p></div><span className="eo-source-label">HISTORICAL_SYNTHETIC_BENCHMARK</span></aside>
    <div className="eo-view-controls"><span>Source: <strong>{sourceName}</strong> · USD/DMT</span><div><label>Data source<select name="historical-source" value={source} onChange={event => chooseSource(event.target.value as OverviewSource)}><option value="postgresql">Historical Database</option><option value="research_csv">Historical Research CSV</option><option value="rolling_research">Latest Research Data</option></select></label><button className="fiq-button" onClick={() => setRefresh(value => value + 1)}>Refresh source</button></div></div>
    <form className="eo-filterbar" aria-label="Dashboard filters" onSubmit={event => { event.preventDefault(); if (!invalidDates) setApplied({ ...draft }) }}>
      <div className="eo-filter-title"><span aria-hidden="true">≡</span> Historical filters<button type="button" onClick={reset}>Reset</button></div>
      <div className="eo-filters">
        <label>From (optional)<input name="start-date" type="date" value={draft.start} onChange={event => update('start', event.target.value)} aria-invalid={invalidDates} aria-describedby={invalidDates ? 'date-error' : undefined} /></label>
        <label>To (optional)<input name="end-date" type="date" value={draft.end} onChange={event => update('end', event.target.value)} aria-invalid={invalidDates} aria-describedby={invalidDates ? 'date-error' : undefined} /></label>
        <label>Route<select name="route" value={draft.route} disabled={!registry} onChange={event => update('route', event.target.value)}><option value="all">All routes</option>{registry?.routes.map(route => <option key={route.route_id} value={route.route_id}>{route.origin_port} → {route.destination_port}</option>)}</select></label>
        <label>Vessel class<select name="vessel" value={draft.vessel} disabled={!registry} onChange={event => update('vessel', event.target.value)}><option value="all">All vessel classes</option>{options.vessels.map(vessel => <option key={vessel}>{vessel}</option>)}</select></label>
        <label>Commodity<select name="commodity" value={draft.commodity} disabled={!registry} onChange={event => update('commodity', event.target.value)}><option value="all">All commodities</option>{options.commodities.map(commodity => <option key={commodity} value={commodity}>{label(commodity)}</option>)}</select></label>
      </div>
      <div className="eo-filter-actions"><p>{JSON.stringify(draft) !== JSON.stringify(applied) ? 'Unapplied filter changes — press Apply filters to refresh the historical view.' : provenance ? `Available archive: ${provenance.coverage_start} to ${provenance.coverage_end}. Blank dates include all available history.` : 'Source coverage will appear after a successful validated read.'}</p><button type="submit" className="fiq-button primary" disabled={invalidDates || state.status === 'loading'}>Apply filters</button></div>
      {invalidDates && <p id="date-error" role="alert" className="eo-error-text">From must be on or before To.</p>}
    </form>
    {provenance?.stale && <aside className="eo-stale" role="status"><strong>Historical archive · not a live feed</strong> Latest available observation: {provenance.coverage_end} ({provenance.historical_age_days} days old). Read time is not the observation timestamp.</aside>}
    <section className="eo-kpis" aria-label="Executive indicators">
      <article className="eo-kpi"><div><h2>Average freight rate</h2><span aria-hidden="true">⌁</span></div><p>{kpis?.average_freight_rate != null ? `$${kpis.average_freight_rate.toFixed(2)}` : '—'}<small>USD/DMT</small></p><footer>Unweighted mean of selected observations</footer></article>
      <article className="eo-kpi"><div><h2>Supported forecasting series</h2><span aria-hidden="true">▥</span></div><p>{integer(kpis?.supported_series_count)}<small>historical series</small></p><footer>Distinct route × vessel × commodity keys</footer></article>
      <article className="eo-kpi"><div><h2>Distinct routes</h2><span aria-hidden="true">⇄</span></div><p>{integer(kpis?.distinct_route_count)}<small>selected lanes</small></p><footer>Historical coverage, not live monitoring</footer></article>
      <article className="eo-kpi eo-kpi-accent"><div><h2>Historical observations</h2><span aria-hidden="true">◇</span></div><p>{integer(kpis?.historical_observation_count)}<small>records</small></p><footer>Validated selected source records</footer></article>
    </section>
    {kpis && <section className="eo-coverage" aria-label="Historical coverage"><div><span>Latest selected observation</span><strong>{kpis.latest_observation_date ?? 'Not Available'}</strong></div><div><span>Vessel class coverage</span><strong>{kpis.vessel_classes.join(' · ') || 'None'}</strong></div><div><span>Commodity coverage</span><strong>{kpis.commodities.map(label).join(' · ') || 'None'}</strong></div></section>}
    {state.status !== 'ready' && <section className="eo-state" role={state.status === 'error' ? 'alert' : 'status'} aria-busy={state.status === 'loading'}><span className="eo-state-icon" aria-hidden="true">{state.status === 'error' ? '!' : '◷'}</span><h2>{state.status === 'loading' ? 'Loading validated history' : state.status === 'empty' ? 'No observations in this date range' : 'Historical source unavailable'}</h2><p>{state.status === 'loading' ? 'Reading and validating the selected source. Previous results are hidden until this request completes.' : state.status === 'empty' ? 'The scenario is supported, but the requested dates contain no records. Reset filters or choose dates within the archive.' : state.error?.message}</p>{state.error && <small>{state.error.code}</small>}<div className="eo-state-actions">{state.status === 'error' && <button className="fiq-button" onClick={() => setRefresh(value => value + 1)}>Retry source</button>}{source === 'postgresql' && state.status === 'error' && <button className="fiq-button primary" onClick={() => chooseSource('research_csv')}>Use validated CSV fallback</button>}{state.status === 'empty' && <button className="fiq-button" onClick={reset}>Reset filters</button>}</div></section>}
    <div className="eo-main-grid">
      {ready && <Panel title="Historical freight trend" subtitle="Selected synthetic observations · USD/DMT" className="eo-trend" action={<span className="eo-chip">{source === 'research_csv' ? 'VALIDATED CSV' : 'POSTGRESQL'}</span>}>
        <TrendAnalytics days={trend} source={source} scenarios={overview?.selected_scenarios ?? []} stale={!!provenance?.stale} forecast={activeForecast} />
      </Panel>}
      <ForecastSnapshot
        state={fcState}
        horizon={fcHorizonDraft}
        origin={fcOriginDraft}
        selectedForecast={activeForecast}
        onHorizonChange={setFcHorizonDraft}
        onOriginChange={setFcOriginDraft}
        onSelectForecastId={setSelectedForecastId}
        onSubmit={() => setFcParams({ horizon: fcHorizonDraft, origin: fcOriginDraft })}
        onReset={() => { setFcHorizonDraft(30); setFcOriginDraft(''); setFcParams({ horizon: 30, origin: '' }); setFcRefresh(v => v + 1) }}
        onRetry={() => setFcRefresh(v => v + 1)}
      />
      <Panel title="Baseline vs. optimized cost" subtitle="Estimated savings"><Unavailable>No optimization run or validated commercial baseline is connected. No savings estimate is presented.</Unavailable></Panel>
      <Panel title="Recommended vessel & route" subtitle="Decision service not integrated"><Unavailable>No solver has been executed. Verify vessel feasibility, draft, tide, berth acceptance and tariffs before any operational decision.</Unavailable><a className="eo-text-link" href="#/vessel-optimization">Open Dashboard 3 What-If workspace ↗</a></Panel>
    </div>
    {ready && <CohortComparison source={source} rows={state.data?.trends.cohorts ?? []} onSelect={row => {
      const next = { ...applied, route: row.route_id, vessel: row.vessel_class, commodity: row.commodity }
      setDraft(next); setApplied(next)
    }} />}
    {ready && <Panel title="Port overview & operational constraints" subtitle="Ports from selected historical records · current operational limits unavailable" className="eo-port-panel" action={<span className="eo-status amber">Verification required</span>}><div className="eo-table-wrap"><table className="eo-port-table"><caption className="eo-sr-only">Selected historical lanes and operational evidence limits</caption><thead><tr><th scope="col">Destination port</th><th scope="col">Historical lane</th><th scope="col">Operational constraints</th><th scope="col">Readiness</th></tr></thead><tbody>{selectedRoutes.map(route => <tr key={route.route_id}><th scope="row">⚓ {route.destination_port}</th><td>{route.origin_port} → {route.destination_port}<small>{route.route_id}</small></td><td>Draft, tide, berth window and terminal acceptance<small>Independent verification required; no live limits supplied</small></td><td><span className="eo-status amber">Not approved</span></td></tr>)}</tbody></table></div></Panel>}
    <div className="eo-bottom-grid">
      <Panel title="Alerts & attention" subtitle="Source and evidence status"><ul className="eo-alert-list">{(provenance?.warnings ?? ['No validated historical response is available. No cached or substitute values are displayed.']).map(message => <li key={message}><span className="eo-alert-icon amber" aria-hidden="true">!</span><div><strong>Research limitation</strong><p>{message}</p></div></li>)}</ul></Panel>
      <Panel title="Recent activity" subtitle="Current read request only · not a persisted audit log"><ol className="eo-activity"><li><span className="eo-activity-dot" /><div><strong>{provenance ? 'Historical source validated' : 'Historical request pending or unavailable'}</strong><p>{sourceName}</p>{provenance && <time dateTime={provenance.read_at_utc}>{provenance.read_at_utc}</time>}</div></li><li><span className="eo-activity-dot" /><div><strong>Forecast and optimizer integration pending</strong><p>No inference, optimization or database write was executed.</p></div></li></ol></Panel>
    </div>
    <section className="eo-provenance"><button className="eo-text-link" onClick={() => setInspected(!inspected)} aria-expanded={inspected} aria-controls="eo-source-details">{inspected ? 'Hide' : 'Inspect'} source & methodology {inspected ? '−' : '+'}</button><span role="status" aria-live="polite">{kpis ? `${kpis.supported_series_count} series / ${kpis.distinct_route_count} routes / ${kpis.historical_observation_count} observations selected` : `View status: ${state.status}`}</span>{inspected && <div id="eo-source-details"><p><strong>Classification:</strong> HISTORICAL_SYNTHETIC_BENCHMARK · <strong>Source:</strong> {sourceName}</p><p>Rates are USD/DMT. Average = sum of selected rates / selected observation count. Chart points average all selected observations in each chosen period, including partial months after date filtering; no volume weighting. Full scenario keys are validated before date filtering. Empty dates produce null rate and zero counts. Source data is revalidated on every request; no server snapshot cache or automatic fallback is used.</p>{provenance && <><p>Archive: {provenance.coverage_start} to {provenance.coverage_end} · {provenance.dataset_observation_count.toLocaleString('en-US')} records / {provenance.dataset_series_count} series · Documented benchmark: {provenance.benchmark_matches_documented ? 'matches validated snapshot' : 'DIFFERS — review source'}</p><p>Logical dataset revision: {provenance.dataset_revision}</p></>}</div>}</section>
  </div>
}
