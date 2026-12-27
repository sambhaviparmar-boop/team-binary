import { ArrowDownRight, Download, GitCompareArrows } from 'lucide-react'
import { useState } from 'react'
import { downloadCsv } from '../../utils/csvExport'
import type { ForecastResult } from '../../types/forecast-types'

type Props = { results: readonly ForecastResult[]; loading: boolean; error: string | null; onCompare: () => void; disabled: boolean }

function amount(value: number, unit: string) { return `${value >= 0 ? '+' : '−'}${Math.abs(value).toFixed(2)} ${unit}` }

export function ForecastComparison({ results, loading, error, onCompare, disabled }: Props) {
  const [downloadState, setDownloadState] = useState('')
  const short = results.find((result) => result.horizonDays === 30)
  const long = results.find((result) => result.horizonDays === 60)
  const complete = results.length === 2 && Boolean(short && long)
    && Boolean(short && long && short.routeId === long.routeId && short.vesselClass === long.vesselClass
      && short.commodity === long.commodity && short.originDate === long.originDate
      && short.modelSha256 === long.modelSha256 && short.dataClassification === long.dataClassification
      && short.currency === long.currency && short.rateUnit === long.rateUnit)
  const delta = short && long ? long.q50 - short.q50 : null
  const percent = short && long && short.q50 !== 0 ? (delta! / Math.abs(short.q50)) * 100 : null
  return (
    <section className="forecast-panel comparison-panel" aria-labelledby="forecast-comparison-title">
      <div className="forecast-panel-heading">
        <div><p className="forecast-eyebrow">TWO VERIFIED HORIZONS · SAME SELECTION</p><h2 id="forecast-comparison-title">30-day vs 60-day</h2></div>
        <button className="forecast-secondary-button" type="button" onClick={onCompare} disabled={disabled || loading}><GitCompareArrows size={15} aria-hidden="true" />{loading ? 'Comparing…' : 'Compare horizons'}</button>
      </div>
      <p className="comparison-note">Runs the selected scenario and origin separately through the frozen service at each supported horizon. Each response remains a single target-date estimate.</p>
      {error && <p className="comparison-error" role="alert">{error}</p>}
      <div className="comparison-export-action"><button className="forecast-secondary-button" type="button" disabled={!complete} onClick={() => {
        if (!short || !long || !complete) return
        try {
          downloadCsv(`FreightIQ_Comparison_${short.routeId}_${short.vesselClass}_${short.originDate}.csv`, [
            'route_id', 'vessel_class', 'commodity', 'forecast_origin_date', 'forecast_horizon_days', 'forecast_target_date',
            'q10', 'q50', 'q90', 'prediction_interval_width', 'median_forecast_difference_vs_30d', 'median_forecast_difference_percent_vs_30d',
            'currency', 'rate_unit', 'model_identity', 'model_sha256', 'data_classification', 'forecast_generated_at', 'export_timestamp',
          ], [short, long].map((result) => [result.routeId, result.vesselClass, result.commodity, result.originDate, result.horizonDays,
            result.targetDate, result.q10, result.q50, result.q90, result.q90 - result.q10, delta, percent, result.currency, result.rateUnit,
            result.modelVersion, result.modelSha256, result.dataClassification, result.generatedAt, new Date().toISOString()]))
          setDownloadState('Comparison CSV download started.')
        } catch {
          setDownloadState('Comparison CSV download failed. Check browser download permissions and retry.')
        }
      }}><Download size={14} aria-hidden="true" /> Export Comparison CSV</button>{downloadState && <span role="status">{downloadState}</span>}</div>
      {short && long ? <div className="comparison-results" aria-live="polite">
        {[short, long].map((result) => <article className="comparison-horizon" key={result.horizonDays}>
          <strong>{result.horizonDays}-day · {result.targetDate}</strong>
          <span>Q10 <b>{result.q10.toFixed(2)}</b></span><span>Q50 <b>{result.q50.toFixed(2)}</b></span><span>Q90 <b>{result.q90.toFixed(2)}</b></span>
          <small>Interval width {amount(result.q90 - result.q10, result.rateUnit).replace('+', '')}</small>
        </article>)}
        <div className="comparison-delta"><span>Q50 change · 60d vs 30d</span><strong>{delta === null ? 'Not available' : amount(delta, long.rateUnit)}</strong><small>{percent === null ? 'Percentage change not available' : `${percent >= 0 ? '+' : '−'}${Math.abs(percent).toFixed(2)}% vs 30-day Q50`}</small></div>
      </div> : <div className="comparison-empty" role="status"><GitCompareArrows size={18} aria-hidden="true" /><span>{loading ? 'Requesting both supported horizons…' : 'No comparison generated for the current selection.'}</span></div>}
      <p className="comparison-caveat"><ArrowDownRight size={13} aria-hidden="true" /><span>The 60-day result is a separate model output, not a compounded or interpolated extension of the 30-day forecast.</span></p>
    </section>
  )
}
