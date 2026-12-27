import { Download } from 'lucide-react'
import { useState } from 'react'
import { downloadCsv } from '../../utils/csvExport'
import type { ForecastResult } from '../../types/forecast-types'

type Props = { forecast: ForecastResult | null; matchesSelection: boolean }

function formatValue(value: number | null | undefined, currency: string | undefined, unit: string | undefined) {
  if (value === null || value === undefined || !Number.isFinite(value)) return 'Not available'
  const formatted = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2, minimumFractionDigits: 2 }).format(value)
  return `${currency ?? ''} ${formatted} ${unit ?? ''}`.trim()
}

export function ForecastSummary({ forecast, matchesSelection }: Props) {
  const [downloadState, setDownloadState] = useState('')
  const width = forecast ? forecast.q90 - forecast.q10 : null
  const medianPosition = forecast && width && width > 0 ? ((forecast.q50 - forecast.q10) / width) * 100 : 50
  const items = [
    { label: 'Q10 · Lower estimate', value: forecast?.q10 },
    { label: 'Q50 · Median estimate', value: forecast?.q50 },
    { label: 'Q90 · Upper estimate', value: forecast?.q90 },
    { label: 'Prediction interval width', value: width },
  ]
  return (
    <section className="forecast-summary-grid" aria-label="Forecast summary">
      {items.map((item, index) => (
        <article className={`forecast-summary-card summary-accent-${index}`} key={item.label}>
          <span>{item.label}</span>
          <strong>{formatValue(item.value, forecast?.currency, forecast?.rateUnit)}</strong>
          <small>{forecast ? 'Selected horizon response' : 'Awaiting forecast response'}</small>
        </article>
      ))}
      {forecast && <div className="forecast-target-result">
        <div className="forecast-target-heading">
          <strong>{forecast.horizonDays}-day forecast target</strong>
          <span>{forecast.targetDate} · {matchesSelection ? 'matches current controls' : 'previous selection response'}</span>
        </div>
        <div className="forecast-interval-track" role="img" aria-label={`Single forecast target ${forecast.targetDate}: Q10 ${forecast.q10.toFixed(2)}, Q50 ${forecast.q50.toFixed(2)}, Q90 ${forecast.q90.toFixed(2)} ${forecast.rateUnit}. No daily forecasts are interpolated.`}>
          <span className="forecast-interval-range" />
          <span className="forecast-interval-median" style={{ left: `${Math.max(0, Math.min(100, medianPosition))}%` }} />
        </div>
        <div className="forecast-interval-labels"><span>Q10 · {forecast.q10.toFixed(2)}</span><span>Q50 · {forecast.q50.toFixed(2)}</span><span>Q90 · {forecast.q90.toFixed(2)} {forecast.rateUnit}</span></div>
        <small className="forecast-target-note">One horizon-specific target value; no artificial daily forecast points or confidence band.</small>
        <div className="forecast-export-actions">
          <button className="forecast-secondary-button" type="button" disabled={!matchesSelection} onClick={() => {
            try {
              downloadCsv(`FreightIQ_${forecast.routeId}_${forecast.vesselClass}_${forecast.horizonDays}D_${forecast.originDate}.csv`, [
                'route_id', 'vessel_class', 'commodity', 'forecast_origin_date', 'forecast_target_date', 'forecast_horizon_days',
                'raw_q10', 'calibrated_q10', 'q50', 'raw_q90', 'calibrated_q90', 'prediction_interval_width', 'currency', 'rate_unit',
                'model_identity', 'model_sha256', 'calibration_identity', 'calibration_sha256', 'feature_cutoff_date', 'data_source',
                'data_classification', 'forecast_generated_at', 'export_timestamp',
              ], [[forecast.routeId, forecast.vesselClass, forecast.commodity, forecast.originDate, forecast.targetDate, forecast.horizonDays,
                forecast.q10Raw, forecast.q10, forecast.q50, forecast.q90Raw, forecast.q90, forecast.q90 - forecast.q10, forecast.currency,
                forecast.rateUnit, forecast.modelVersion, forecast.modelSha256, forecast.calibrationProvenance, forecast.calibrationSha256,
                forecast.latestObservationDate, forecast.observationSource, forecast.dataClassification, forecast.generatedAt, new Date().toISOString()]])
              setDownloadState('Forecast CSV download started.')
            } catch {
              setDownloadState('Forecast CSV download failed. Check browser download permissions and retry.')
            }
          }}><Download size={14} aria-hidden="true" /> Download Forecast CSV</button>
          {!matchesSelection && <small>Change controls back to this forecast’s inputs before exporting.</small>}
          {downloadState && <span role="status">{downloadState}</span>}
        </div>
      </div>}
    </section>
  )
}
