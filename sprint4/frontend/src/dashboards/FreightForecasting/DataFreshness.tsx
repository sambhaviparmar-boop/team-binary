import { Download, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { downloadCsv } from '../../utils/csvExport'
import type { ForecastCapabilities, ForecastResult, ForecastSelection, HistoricalSeries } from '../../types/forecast-types'

type Props = {
  capabilities?: ForecastCapabilities
  selection: ForecastSelection
  forecast: ForecastResult | null
  forecastMatchesSelection: boolean
  history?: HistoricalSeries
  historyMatchesSelection: boolean
  historyLoading: boolean
  historyError: boolean
  lastSuccessfulApiRetrieval: number | null
}

function timestamp(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return 'Not available'
  const date = typeof value === 'number' ? new Date(value) : new Date(value)
  return Number.isNaN(date.valueOf()) ? 'Not available' : date.toISOString()
}

export function DataFreshness({ capabilities, selection, forecast, forecastMatchesSelection, history, historyMatchesSelection, historyLoading, historyError, lastSuccessfulApiRetrieval }: Props) {
  const [exportStatus, setExportStatus] = useState('')
  const selectedHistory = historyMatchesSelection ? history : undefined
  const historyState = historyLoading ? 'Loading selected source…'
    : historyError ? 'Selected source unavailable; no fallback used'
      : selectedHistory ? (selectedHistory.source === 'database' ? 'Database (read-only)' : 'Historical research dataset · synthetic benchmark')
        : 'Source metadata unavailable'
  const targetForecast = forecastMatchesSelection ? forecast : null
  const fields = [
    ['Dataset coverage', capabilities ? `${capabilities.earliestObservationDate} to ${capabilities.latestObservationDate}` : 'Not available'],
    ['Historical source', historyState],
    ['Selected observation window', selectedHistory ? `${selectedHistory.requestedStartDate} to ${selectedHistory.requestedEndDate}` : 'Not available'],
    ['Observations loaded', selectedHistory ? `${selectedHistory.observationCount} · ${selectedHistory.dataClassification}` : 'Not available'],
    ['Latest available observation', selectedHistory?.latestAvailableObservationDate ?? capabilities?.latestObservationDate ?? 'Not available'],
    ['Forecast origin', targetForecast?.originDate ?? `${selection.originDate} · selected`],
    ['Forecast target date', targetForecast?.targetDate ?? 'Not available'],
    ['Feature cutoff date', targetForecast?.latestObservationDate ?? 'Not available'],
    ['Model identity', targetForecast?.modelVersion ?? capabilities?.modelIdentifier ?? 'Not available'],
    ['Calibration status', targetForecast ? `Frozen calibrated quantiles · ${targetForecast.calibrationProvenance}` : 'Not available'],
    ['Forecast generated at', timestamp(targetForecast?.generatedAt)],
    ['Last successful API retrieval', timestamp(lastSuccessfulApiRetrieval)],
  ] as const

  function exportHistorical() {
    if (!selectedHistory) return
    const observations = [...selectedHistory.observations].sort((left, right) => left.assessmentDate.localeCompare(right.assessmentDate))
    try {
      downloadCsv(`FreightIQ_History_${selectedHistory.routeId}_${selectedHistory.vesselClass}_${selectedHistory.requestedStartDate}_${selectedHistory.requestedEndDate}.csv`, [
        'assessment_date', 'route_id', 'vessel_class', 'commodity', 'historical_freight_rate', 'rate_unit', 'data_source',
        'data_classification', 'source_identifier', 'available_source_identifiers',
      ], observations.map((point) => [point.assessmentDate, selectedHistory.routeId, selectedHistory.vesselClass, selectedHistory.commodity,
        point.freightRate, point.rateUnit, selectedHistory.source, point.dataClassification, point.sourceIdentity, selectedHistory.sourceIdentity.join('; ')]))
      setExportStatus(`${observations.length} historical observation rows exported in date order.`)
    } catch {
      setExportStatus('Historical CSV download failed. Check browser download permissions and retry.')
    }
  }

  return (
    <section className="forecast-panel freshness-panel" aria-labelledby="data-freshness-title">
      <div className="forecast-panel-heading">
        <div><p className="forecast-eyebrow">DATA AND RESPONSE TIMING</p><h2 id="data-freshness-title">Data availability & freshness</h2></div>
        <button className="forecast-secondary-button" type="button" disabled={!selectedHistory} onClick={exportHistorical} aria-describedby="historical-export-note"><Download size={14} aria-hidden="true" /> Download Historical Data CSV</button>
      </div>
      <dl className="freshness-grid">{fields.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      {!selectedHistory && <p className="freshness-note" id="historical-export-note">{historyLoading ? 'Historical CSV is unavailable until the selected source finishes loading.' : historyError ? 'Selected historical source is unavailable. Explicitly select the research CSV to export its observations.' : 'Historical export is disabled until matching observations are loaded.'}</p>}
      {selectedHistory && <p className="freshness-note" id="historical-export-note">Export contains only the currently selected route, vessel, commodity, source, and date window, bounded by forecast origin {selection.originDate}. No later observations are included.</p>}
      {exportStatus && <p className="freshness-export-status" role="status"><RefreshCw size={13} aria-hidden="true" />{exportStatus}</p>}
    </section>
  )
}
