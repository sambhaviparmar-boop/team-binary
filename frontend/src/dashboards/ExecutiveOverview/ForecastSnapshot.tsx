import { CompletionActivity } from './EvidenceSummary'
import { ReportActions } from './ReportActions'
import { forecastRows } from './reportExport'
import type { ForecastHorizon, ForecastOverviewResponse, ScenarioForecast } from './overviewApi'
import type { HistoricalForecastState } from './useHistoricalForecast'

const label = (value: string) => value.replaceAll('_', ' ')

interface ForecastSnapshotProps {
  state: HistoricalForecastState
  horizon: ForecastHorizon
  origin: string
  selectedForecast: ScenarioForecast | null
  onHorizonChange: (h: ForecastHorizon) => void
  onOriginChange: (origin: string) => void
  onSelectForecastId: (id: string) => void
  onSubmit: () => void
  onReset: () => void
  exportDisabled?: boolean
  onRetry: () => void
}

export function ForecastSnapshot({
  state,
  horizon,
  origin,
  selectedForecast,
  onHorizonChange,
  onOriginChange,
  onSelectForecastId,
  onSubmit,
  onReset,
  onRetry,
  exportDisabled = false,
}: ForecastSnapshotProps) {
  const data: ForecastOverviewResponse | null = state.data
  const forecasts = data?.forecasts ?? []
  const active = selectedForecast ?? forecasts[0] ?? null
  const ev = data?.evaluation

  return (
    <section className="eo-panel">
      <CompletionActivity evidenceLabel="Response read time" response={data} ready={!!data&&(state.status==='ready'||state.status==='empty')} source={data?.provenance.source??'postgresql'} action="Historical forecast request" status={state.status==='empty'?'Completed; no matching forecasts':'Completed; validated'} evidenceAt={data?.provenance.read_at_utc} />
      <header className="eo-panel-head">
        <div>
          <h2>Forecast snapshot</h2>
          <p>Q10 / Q50 / Q90 · LightGBM retrospective synthetic model output · USD/DMT</p>
        </div>
        {data && <span className="eo-chip">{data.provenance.classification}</span>}
      </header>

      <ReportActions kind="forecast" disabled={exportDisabled || state.status!=='ready' || !active || !data} rows={()=>data&&active?forecastRows(data,active):[]} />
      <form
        className="eo-analytics-tools"
        aria-label="Historical forecast controls"
        onSubmit={e => { e.preventDefault(); onSubmit() }}
      >
        <label>
          Horizon
          <select
            value={String(horizon)}
            onChange={e => onHorizonChange(Number(e.target.value) as ForecastHorizon)}
          >
            <option value="30">30 days</option>
            <option value="60">60 days</option>
          </select>
        </label>
        <label>
          Forecast origin (2021–2025 benchmark)
          <input
            type="date"
            value={origin}
            min="2021-01-31"
            max="2026-01-01"
            onChange={e => onOriginChange(e.target.value)}
          />
        </label>
        <button type="submit" className="fiq-button primary" disabled={state.status === 'loading'}>
          Run forecast
        </button>
        <button type="button" className="fiq-button" onClick={onReset} disabled={state.status === 'loading'}>
          Reset
        </button>
      </form>

      {state.status === 'loading' && (
        <div className="eo-inline-empty" role="status" aria-busy="true">
          <strong>Generating retrospective forecast</strong>
          <small>Running frozen LightGBM inference on validated historical observations. Prior predictions are hidden.</small>
        </div>
      )}

      {state.status === 'error' && (
        <div className="eo-inline-empty" role="alert">
          <strong>Forecast unavailable ({state.error?.code})</strong>
          <small>{state.error?.message}</small>
          <button type="button" className="fiq-button" onClick={onRetry}>Retry forecast</button>
        </div>
      )}

      {state.status === 'empty' && (
        <div className="eo-inline-empty" role="status">
          <strong>Not Available</strong>
          <small>No forecast rows were returned for this selection.</small>
        </div>
      )}

      {state.status === 'ready' && data && active && (
        <>
          <p className="eo-research-archive">
            <strong>Retrospective synthetic model output — not a live or approved operational forecast.</strong>{' '}
            Mode: {data.provenance.mode} · Operational ready: {String(data.provenance.operational_ready)}
          </p>

          {forecasts.length > 1 && (
            <label className="eo-research-scenario">
              Forecast scenario ({forecasts.length} matching)
              <select value={active.forecast_id} onChange={e => onSelectForecastId(e.target.value)}>
                {forecasts.map(row => (
                  <option key={row.forecast_id} value={row.forecast_id}>
                    {row.route_id} · {row.vessel_class} · {label(row.commodity)}
                  </option>
                ))}
              </select>
            </label>
          )}

          <div className="eo-research-quantiles">
            {(['q10', 'q50', 'q90'] as const).map(key => (
              <div key={key}>
                <span>{key.toUpperCase()}</span>
                <strong>${active[key].toFixed(2)}</strong>
                <small>USD/DMT</small>
              </div>
            ))}
          </div>

          <dl className="eo-research-metadata">
            <div><dt>Scenario</dt><dd>{active.route_id} · {active.vessel_class} · {label(active.commodity)}</dd></div>
            <div><dt>Forecast origin</dt><dd>{active.forecast_origin}</dd></div>
            <div><dt>Observation cutoff</dt><dd>{active.observation_cutoff}</dd></div>
            <div><dt>Target / horizon</dt><dd>{active.target_date} / {active.horizon_days} days</dd></div>
            <div><dt>Model</dt><dd>{data.provenance.model_version}</dd></div>
            <div><dt>Source</dt><dd>{data.provenance.source} · {data.provenance.classification}</dd></div>
          </dl>

          {ev && (
            <div className="eo-stale eo-indicators">
              <strong>2025 retrospective synthetic evaluation</strong>
              {ev.status === 'verified' ? (
                <>
                  <br />
                  Q50 MAPE: {ev.q50_mape_pct?.toFixed(2)}% · Empirical coverage: {ev.empirical_coverage_pct?.toFixed(2)}%
                  {ev.interval_width_usd_dmt != null ? ` · Mean width: $${ev.interval_width_usd_dmt.toFixed(2)}/DMT` : ''} · n = {ev.sample_count?.toLocaleString('en-US')}
                  <br />
                  <span>{ev.scope_note}</span>
                </>
              ) : (
                <><br /><span>{ev.scope_note}</span></>
              )}
            </div>
          )}
        </>
      )}
    </section>
  )
}
