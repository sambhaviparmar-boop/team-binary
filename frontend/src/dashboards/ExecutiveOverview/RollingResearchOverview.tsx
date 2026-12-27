import { CompletionActivity, EvidenceSummary, SessionActivity } from './EvidenceSummary'
import { ReportActions } from './ReportActions'
import { researchForecastRows } from './reportExport'
import { OptimizationPanel } from './OptimizationPanel'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { allResearchFilters, loadResearch } from './researchApi'
import type { OverviewSource, ResearchFilters, ResearchPayload, ResearchScenario } from './researchApi'

import { TrendAnalytics } from './TrendAnalytics'
const format = (value: number | undefined) => value === undefined ? '—' : value.toLocaleString('en-US')
const label = (value: string) => value.replaceAll('_', ' ')
function Panel({ title, children, subtitle }: { title: string; subtitle: string; children: ReactNode }) {
  return <section className="eo-panel"><header className="eo-panel-head"><div><h2>{title}</h2><p>{subtitle}</p></div></header>{children}</section>
}

export function RollingResearchOverview({ onSourceChange }: { onSourceChange: (source: OverviewSource) => void }) {
  const [draft, setDraft] = useState(allResearchFilters)
  const [filters, setFilters] = useState(allResearchFilters)
  const [refresh, setRefresh] = useState(0)
  const requestKey = JSON.stringify([filters, refresh])
  const [state, setState] = useState<{ key: string; data: ResearchPayload | null; error: string | null }>({ key: requestKey, data: null, error: null })
  const registry = useRef<ResearchScenario[]>([])
  const [forecastId, setForecastId] = useState('')
  useEffect(() => {
    let disposed = false
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 160000)
    setState({ key: requestKey, data: null, error: null })
    void loadResearch(filters, controller.signal).then(data => {
      if (!disposed) { registry.current = data.scenarios; setState({ key: requestKey, data, error: null }) }
    }).catch((error: unknown) => {
      if (!disposed) setState({ key: requestKey, data: null, error: controller.signal.aborted ? 'Research request timed out. Retry the authenticated source.' : error instanceof Error ? error.message : 'Research source is unreachable.' })
    }).finally(() => window.clearTimeout(timeout))
    return () => { disposed = true; controller.abort(); window.clearTimeout(timeout) }
  }, [filters, refresh, requestKey])
  const visible = state.key === requestKey ? state : { key: requestKey, data: null, error: null }
  const data = visible.data
  const coverage = data?.status === 'unavailable' ? undefined : data?.coverage
  const loading = !data && !visible.error
  const scenarios = data?.scenarios ?? registry.current
  const routes = [...new Map(scenarios.map(row => [row.route_id, row])).values()]
  const matchingRoute = scenarios.filter(row => draft.route === 'all' || row.route_id === draft.route)
  const vessels = [...new Set(matchingRoute.map(row => row.vessel_class))].sort()
  const commodities = [...new Set(matchingRoute.filter(row => draft.vessel === 'all' || row.vessel_class === draft.vessel).map(row => row.commodity))].sort()
  const forecast = data?.forecasts.find(row => row.forecast_id === forecastId) ?? data?.forecasts[0]
  const trend = useMemo(() => data?.trend.map(row => ({ date: row.date, rate: row.average_rate, count: row.observation_count })) ?? [], [data])
  const invalidCutoff = !!draft.cutoff && (!Number.isFinite(Date.parse(draft.cutoff + 'Z')) || Date.parse(draft.cutoff + 'Z') > Date.now())
  function update(key: keyof ResearchFilters, value: string) { setDraft(previous => ({ ...previous, [key]: value, ...(key === 'route' ? { vessel: 'all', commodity: 'all' } : key === 'vessel' ? { commodity: 'all' } : {}) })) }
  function reset() { setDraft(allResearchFilters); setFilters(allResearchFilters); setRefresh(value => value + 1) }
  return <div className="eo-page">
    <CompletionActivity evidenceLabel="Response read time" response={data} ready={!!data&&(data.status==='ready'||data.status==='empty')} source="rolling_research" action="Research source read with publication retrieval" status={data?.status==='empty'?'Completed; empty selection':'Completed; authenticated'} evidenceAt={data?.read_at_utc} />
    <header className="eo-heading"><div><p className="fiq-eyebrow">FREIGHT INTELLIGENCE / DASHBOARD 01</p><h1>Executive Overview</h1><p className="eo-description">Latest available authenticated research, with publication evidence.</p></div><a className="fiq-button primary" href="#/vessel-optimization">Explore What-If ↗</a></header>
    <ReportActions kind="executive" disabled={loading || data?.status!=='ready' || invalidCutoff || draft.route!==filters.route || draft.vessel!==filters.vessel || draft.commodity!==filters.commodity || (draft.cutoff?new Date(draft.cutoff+'Z').toISOString():'')!==filters.cutoff} />
    <p className="eo-print-context">Applied research filters: {JSON.stringify(filters)} · Archived synthetic research replay</p>
    <aside className="eo-research" aria-label="Research provenance"><span className="eo-research-symbol" aria-hidden="true">i</span><div><strong>Synthetic Research Data — Not Approved for Operational Use</strong><p>Authenticated rolling ledger observations and sealed forecasts. These are synthetic research values, not real-time market prices. Historical and research stores remain separate.</p></div><span className="eo-source-label">RESEARCH_ONLY_UNAPPROVED_SIMULATION</span></aside>
    <div className="eo-view-controls"><span>Source: <strong>Authenticated rolling research ledger</strong> · USD/DMT</span><div><label>Data source<select value="rolling_research" onChange={event => onSourceChange(event.target.value as OverviewSource)}><option value="postgresql">Historical Database</option><option value="research_csv">Historical Research CSV</option><option value="rolling_research">Latest Research Data</option></select></label><button className="fiq-button" onClick={() => setRefresh(value => value + 1)}>Refresh source</button></div></div>
    <form className="eo-filterbar" aria-label="Research filters" onSubmit={event => { event.preventDefault(); if (!invalidCutoff) setFilters({ ...draft, cutoff: draft.cutoff ? new Date(draft.cutoff + 'Z').toISOString() : '' }) }}>
      <div className="eo-filter-title">Research view<button type="button" onClick={reset}>Reset</button></div><div className="eo-filters eo-research-filters">
        <label>Decision cutoff (UTC)<input type="datetime-local" value={draft.cutoff} aria-invalid={invalidCutoff} onChange={event => update('cutoff', event.target.value)} /></label>
        <label>Route<select value={draft.route} disabled={!scenarios.length} onChange={event => update('route', event.target.value)}><option value="all">All routes</option>{routes.map(row => <option value={row.route_id} key={row.route_id}>{row.origin_port} → {row.destination_port}</option>)}</select></label>
        <label>Vessel class<select value={draft.vessel} disabled={!scenarios.length} onChange={event => update('vessel', event.target.value)}><option value="all">All vessel classes</option>{vessels.map(value => <option key={value}>{value}</option>)}</select></label>
        <label>Commodity<select value={draft.commodity} disabled={!scenarios.length} onChange={event => update('commodity', event.target.value)}><option value="all">All commodities</option>{commodities.map(value => <option value={value} key={value}>{label(value)}</option>)}</select></label>
      </div><div className="eo-filter-actions"><p>Blank cutoff uses server time. Only completed observation days and publications available by the cutoff are eligible. Recent trend shows up to 90 daily means.</p><button className="fiq-button primary" disabled={loading || invalidCutoff}>Apply filters</button></div>{invalidCutoff && <p className="eo-error-text" role="alert">Choose a valid cutoff at or before the current time.</p>}
    </form>
    {(loading || visible.error || data?.status !== 'ready') && <section className="eo-state" role={visible.error || data?.status === 'unavailable' ? 'alert' : 'status'} aria-busy={loading}><h2>{loading ? 'Loading authenticated research' : visible.error ? 'Research request failed' : data?.status === 'empty' ? 'No eligible research observations' : 'Research source unavailable'}</h2><p>{visible.error ?? (loading ? 'Verifying existing publications and read-only research database evidence. Previous values are hidden.' : data?.status === 'empty' ? 'No observations were available at this decision cutoff and scenario. No later values are substituted.' : 'Required authenticated evidence or reader configuration is unavailable. No substitute source is served.')}</p><button className="fiq-button" onClick={() => setRefresh(value => value + 1)}>Retry source</button></section>}
    {data?.stale && <aside className="eo-stale" role="status"><strong>Stale research archive · not a live market feed</strong> Latest selected observation: {data.latest_observation_date ?? 'Not Available'}. Pipeline: {data.pipeline.state}.</aside>}
    <section className="eo-kpis" aria-label="Research indicators">
      <article className="eo-kpi"><div><h2>Latest available day mean</h2></div><p>{data?.latest_freight_rate != null ? `$${data.latest_freight_rate.toFixed(2)}` : '—'}<small>USD/DMT</small></p><footer>Arithmetic mean of selected scenarios on latest date</footer></article>
      <article className="eo-kpi"><div><h2>Supported research series</h2></div><p>{format(coverage?.supported_series_count)}<small>scenario keys</small></p><footer>Authenticated research registry</footer></article>
      <article className="eo-kpi"><div><h2>Research routes</h2></div><p>{format(coverage?.route_count)}<small>available lanes</small></p><footer>Coverage does not imply operational approval</footer></article>
      <article className="eo-kpi eo-kpi-accent"><div><h2>Available research observations</h2></div><p>{format(coverage?.observation_count)}<small>eligible records</small></p><footer>{format(coverage?.selected_observation_count)} selected by filters</footer></article>
    </section>
    {data && <section className="eo-coverage" aria-label="Research coverage"><div><span>Latest selected observation</span><strong>{data.latest_observation_date ?? 'Not Available'}</strong></div><div><span>Supported vessels</span><strong>{[...new Set(data.selected_scenarios.map(row => row.vessel_class))].join(' · ') || 'None'}</strong></div><div><span>Supported commodities</span><strong>{[...new Set(data.selected_scenarios.map(row => label(row.commodity)))].join(' · ') || 'None'}</strong></div></section>}
    <div className="eo-main-grid">
      <Panel title="Recent research freight trend" subtitle="Daily mean of selected synthetic observations · USD/DMT">{trend.length ? <TrendAnalytics days={trend} source="rolling_research" scenarios={data?.selected_scenarios ?? []} cutoff={data?.decision_cutoff} stale={!!data?.stale} /> : <div className="eo-inline-empty"><strong>Not Available</strong><small>No eligible trend values.</small></div>}</Panel>
      <Panel title="Published forecast snapshot" subtitle="Q10 / Q50 / Q90 · calibrated published quantiles, not observed outcomes">
        <ReportActions kind="forecast" disabled={!forecast || data?.status!=='ready' || draft.route!==filters.route || draft.vessel!==filters.vessel || draft.commodity!==filters.commodity || invalidCutoff || (draft.cutoff?new Date(draft.cutoff+'Z').toISOString():'')!==filters.cutoff} rows={()=>data&&forecast?researchForecastRows(data,forecast):[]} />
        {forecast ? <><label className="eo-research-scenario">Published scenario<select value={forecast.forecast_id} onChange={event => setForecastId(event.target.value)}>{data?.forecasts.map(row => <option key={row.forecast_id} value={row.forecast_id}>{row.route_id} · {row.vessel_class} · {label(row.commodity)}</option>)}</select></label>
          <p className="eo-research-archive"><strong>{forecast.current_planning_eligible ? 'Eligible research publication' : 'Archived snapshot — not current planning guidance'}</strong></p>
          <div className="eo-research-quantiles">{(['q10', 'q50', 'q90'] as const).map(key => <div key={key}><span>{key.toUpperCase()}</span><strong>${Number(forecast[key]).toFixed(2)}</strong><small>USD/DMT</small></div>)}</div>
          <dl className="eo-research-metadata"><div><dt>Forecast origin</dt><dd>{forecast.forecast_origin}</dd></div><div><dt>Target / horizon</dt><dd>{forecast.target_date} / {forecast.horizon_days} days</dd></div><div><dt>Observation cutoff</dt><dd>{forecast.observation_cutoff}</dd></div><div><dt>Publication available</dt><dd>{forecast.available_at}</dd></div><div><dt>Eligibility cutoff</dt><dd>{forecast.eligibility_cutoff}</dd></div><div><dt>Model</dt><dd>{forecast.model_version}</dd></div><div><dt>Verification</dt><dd>Sealed ledger + read-only projection</dd></div></dl>
          <p className="eo-description">Detailed forecast controls remain reserved for Dashboard 2. No model was scored or retrained.</p></> : <div className="eo-inline-empty"><strong>Not Available</strong><small>No eligible, authenticated, projection-verified publication is available. Late catch-up values are rejected.</small></div>}
      </Panel>
      <Panel title="Research pipeline status" subtitle="Current read-only health summary; detailed diagnostics remain in Dashboard 4 scope"><dl className="eo-research-metadata"><div><dt>Pipeline</dt><dd>{data?.pipeline.state ?? 'Not Available'}</dd></div><div><dt>Research database</dt><dd>{data?.pipeline.database_connectivity ?? 'Unverified'}</dd></div><div><dt>Last successful synchronization</dt><dd>{data?.pipeline.last_successful_synchronization ?? 'Not Available'}</dd></div><div><dt>Latest synchronized observation</dt><dd>{data?.pipeline.latest_synchronized_observation_date ?? 'Not Available'}</dd></div><div><dt>Last successful publication</dt><dd>{data?.pipeline.latest_successful_publication_run ?? 'Not Available'}</dd></div><div><dt>Publication gap</dt><dd>{data?.pipeline.missed_publication_days == null ? 'Not Available' : `${data.pipeline.missed_publication_days} calendar origin days`}</dd></div></dl>{data?.pipeline.schedulers.map(row => <p className="eo-description" key={row.name}><strong>{label(row.name)}: {label(row.status)}</strong> · configured {row.configured_local_time} {row.timezone}<br />Next verified execution: {row.next_execution ?? 'Not Available'}</p>)}</Panel>
      <OptimizationPanel key={JSON.stringify([filters, data?.revision])} source="rolling_research"
        eligible={filters.route==='all'||filters.route==='AUS-HYD-PRD'}
        archive={forecast?{origin:forecast.forecast_origin,planning:forecast.available_at}:undefined} />
    </div>
    <div className="eo-bottom-grid">
      <EvidenceSummary source="rolling_research" status={visible.error?'error':data?.status??'loading'} stale={data?.stale} integrity={data?.integrity} publication={data?.forecast_status} warnings={data?.warnings??[]} schedulers={data?.pipeline.schedulers} />
      <SessionActivity />
    </div>
    {data && <Panel title="Source evidence & limitations" subtitle={`Read ${data.read_at_utc} · decision cutoff ${data.decision_cutoff}`}><p className="eo-description">Eligible source coverage: {data.coverage.start ?? 'None'} to {data.coverage.end ?? 'None'} · Integrity: {data.integrity}. Revision: {data.revision ?? 'Not Available'}.</p></Panel>}
  </div>
}
