import { lazy, Suspense, useMemo, useState } from 'react'
import { aggregate, downloadCsv, indicators } from './analytics'
import type { DailyRate, Period } from './analytics'
import type { HistoricalScenario, ScenarioForecast } from './overviewApi'
import type { OverviewSource } from './researchApi'

const ResearchChart = lazy(() => import('./ResearchChart').then(m => ({ default: m.ResearchChart })))
const names = { day: 'Daily', week: 'Weekly', month: 'Monthly' }
const fmt = (v: number | null) => v === null ? 'Insufficient history' : v.toFixed(2)

export function TrendAnalytics({ days, source, scenarios, cutoff = '', stale, forecast = null }: {
  days: DailyRate[]; source: OverviewSource; scenarios: HistoricalScenario[]; cutoff?: string; stale: boolean; forecast?: ScenarioForecast | null
}) {
  const research = source === 'rolling_research'
  const [period, setPeriod] = useState<Period>(research ? 'day' : 'month')
  const [expanded, setExpanded] = useState(false)
  const points = useMemo(() => aggregate(days, period), [days, period])
  const single = scenarios.length === 1
  const stats = useMemo(() => indicators(single ? days : []), [days, single])
  const classification = research ? 'RESEARCH_ONLY_UNAPPROVED_SIMULATION' : 'HISTORICAL_SYNTHETIC_BENCHMARK'
  function exportTrend() {
    if (!points.length || !points[0].rate || !Number.isFinite(points[0].rate)) return
    const baseRate = points[0].rate
    const baseBdi = points[0].bdi != null && Number.isFinite(points[0].bdi) && points[0].bdi > 0 ? points[0].bdi : null
    const baseBpi = points[0].bpi != null && Number.isFinite(points[0].bpi) && points[0].bpi > 0 ? points[0].bpi : null
    const ids = scenarios.map(s => [s.route_id,s.vessel_class,s.commodity].join('/')).join('; ')
    downloadCsv(source + '-' + period + '-trend.csv', [
      ['source','classification','stale','decision_cutoff_utc','scenarios','aggregation','bucket_start','first_observed','last_observed','observed_days','observations','mean_rate','unit','synthetic_bdi_proxy_mean','synthetic_bpi_proxy_mean','freight_first_bucket_100','bdi_first_bucket_100','bpi_first_bucket_100'],
      ...points.map(p => [source,classification,String(stale),cutoff,ids,period,p.date,p.start,p.end,p.days,p.count,p.rate,'USD/DMT',p.bdi,p.bpi,
        100*p.rate/baseRate, p.bdi != null && baseBdi != null ? 100*p.bdi/baseBdi : null,
        p.bpi != null && baseBpi != null ? 100*p.bpi/baseBpi : null]),
    ])
  }
  return <>
    <div className="eo-analytics-tools"><label>Aggregation <select value={period} onChange={e => setPeriod(e.target.value as Period)}>{Object.entries(names).map(([key,name]) => <option key={key} value={key}>{name}</option>)}</select></label><button type="button" className="fiq-button" onClick={exportTrend} disabled={!points.length}>Export trend CSV</button></div>
    <Suspense fallback={<p role="status">Loading freight chart…</p>}><ResearchChart trend={points} period={period} single={single} research={research} forecast={single && forecast && ['route_id', 'vessel_class', 'commodity'].every(key =>
      scenarios[0][key as keyof HistoricalScenario] === forecast[key as keyof ScenarioForecast]) ? forecast : null} /></Suspense>
    <p className="eo-panel-note">{days[0]?.date} to {days.at(-1)?.date} · {days.reduce((n,d) => n+d.count,0).toLocaleString('en-US')} observations · {points.length} buckets. Each rate is the mean of available observations. Weeks start Monday. Partial periods use observed days only.</p>
    {single ? <p className="eo-stale eo-indicators"><strong>Latest scenario indicators</strong><br/>Daily change: {fmt(stats.change)}{stats.change != null && '%'} {stats.change != null && (stats.change > 0 ? '(rising)' : stats.change < 0 ? '(falling)' : '(flat)')} · 7-day mean: {fmt(stats.mean)} USD/DMT · 7-return volatility: {fmt(stats.volatility)}{stats.volatility != null && '%'}<br/>Consecutive calendar days only. Volatility is the sample standard deviation of seven daily percentage returns, without annualization.</p> : <p className="eo-panel-note">Select one route, vessel and commodity to see daily change, 7-day mean and volatility.</p>}
    <details className="eo-research-details" onToggle={e => setExpanded(e.currentTarget.open)}><summary>View accessible data</summary>{expanded && <table><caption>{names[period]} observed freight means · USD/DMT. Index columns are synthetic daily proxies averaged over observed dates.</caption><thead><tr>{['Bucket','Coverage','Rate','Records',...(!research ? ['BDI proxy','BPI proxy'] : [])].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{points.map(p => <tr key={p.date}><th scope="row">{p.date}</th><td>{p.start} – {p.end}</td><td>{p.rate.toFixed(4)}</td><td>{p.count}</td>{!research && <><td>{p.bdi?.toFixed(2) ?? 'Unavailable'}</td><td>{p.bpi?.toFixed(2) ?? 'Unavailable'}</td></>}</tr>)}</tbody></table>}</details>
  </>
}
