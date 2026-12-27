import { RotateCcw, Sparkles } from 'lucide-react'
import type { ForecastCapabilities, ForecastSelection, HistoricalSource } from '../../types/forecast-types'

type Props = {
  selection: ForecastSelection
  capabilities: ForecastCapabilities | undefined
  capabilitiesLoading: boolean
  capabilitiesError: string | null
  generating: boolean
  historyStartDate: string
  historyEndDate: string
  historySource: HistoricalSource
  onChange: (selection: ForecastSelection) => void
  onReset: () => void
  onRetryCapabilities: () => void
  onGenerate: () => void
  onHistoryRangeChange: (startDate: string, endDate: string) => void
  onHistorySourceChange: (source: HistoricalSource) => void
}

const routeLabels: Record<string, string> = {
  'AUS-HYD-HLD': 'AUS-HYD-HLD · Hay Point → Haldia',
  'AUS-HYD-PRD': 'AUS-HYD-PRD · Hay Point → Paradip',
  'AUS-HYD-VIZ': 'AUS-HYD-VIZ · Hay Point → Visakhapatnam',
}

const unique = (values: string[]) => [...new Set(values)]

export function ForecastControls({
  selection,
  capabilities,
  capabilitiesLoading,
  capabilitiesError,
  generating,
  historyStartDate,
  historyEndDate,
  historySource,
  onChange,
  onReset,
  onRetryCapabilities,
  onGenerate,
  onHistoryRangeChange,
  onHistorySourceChange,
}: Props) {
  const scenarios = capabilities?.supportedScenarios ?? []
  const horizons = capabilities?.supportedHorizons ?? []
  const ready = capabilities?.forecastServiceAvailable === true
  const routeOptions = unique(scenarios.map((scenario) => scenario.routeId))
  const vesselOptions = unique(scenarios.filter((scenario) => scenario.routeId === selection.routeId).map((scenario) => scenario.vesselClass))
  const commodityOptions = unique(scenarios.filter((scenario) => scenario.routeId === selection.routeId && scenario.vesselClass === selection.vesselClass).map((scenario) => scenario.commodity))
  const supported = scenarios.some((scenario) => scenario.routeId === selection.routeId
    && scenario.vesselClass === selection.vesselClass && scenario.commodity === selection.commodity)
    && horizons.includes(selection.horizonDays)
  const validDate = Boolean(selection.originDate)
    && selection.originDate >= (capabilities?.earliestObservationDate ?? '9999-12-31')
    && selection.originDate <= (capabilities?.latestObservationDate ?? '0000-01-01')
  const canGenerate = ready && supported && validDate && !generating

  function chooseRoute(routeId: string) {
    const next = scenarios.find((scenario) => scenario.routeId === routeId)
    if (next) onChange({ ...selection, ...next })
  }

  function chooseVessel(vesselClass: string) {
    const next = scenarios.find((scenario) => scenario.routeId === selection.routeId && scenario.vesselClass === vesselClass)
    if (next) onChange({ ...selection, ...next })
  }

  return (
    <section className="forecast-panel forecast-controls" aria-labelledby="forecast-controls-title">
      <div className="forecast-panel-heading">
        <div><p className="forecast-eyebrow">FROZEN RESEARCH MODEL</p><h2 id="forecast-controls-title">Forecast controls</h2></div>
        <span className="forecast-source-tag">
          {capabilitiesLoading ? 'Loading capabilities…' : ready ? `${scenarios.length} verified scenarios` : 'Capabilities unavailable'}
        </span>
      </div>
      <p className="forecast-panel-intro">Select a supported scenario and historical origin. The backend returns one forecast point at the selected 30- or 60-day horizon.</p>
      <div className="forecast-form-grid">
        <label className="forecast-field">
          <span>Shipping route</span>
          <select aria-label="Shipping route" value={selection.routeId} disabled={!ready} onChange={(event) => chooseRoute(event.target.value)}>
            {!ready && <option value={selection.routeId}>{capabilitiesLoading ? 'Loading routes…' : 'Routes unavailable'}</option>}
            {routeOptions.map((route) => <option key={route} value={route}>{routeLabels[route] ?? route}</option>)}
          </select>
        </label>
        <label className="forecast-field">
          <span>Vessel class</span>
          <select aria-label="Vessel class" value={selection.vesselClass} disabled={!ready} onChange={(event) => chooseVessel(event.target.value)}>
            {!ready && <option value={selection.vesselClass}>{capabilitiesLoading ? 'Loading vessels…' : 'Unavailable'}</option>}
            {vesselOptions.map((vessel) => <option key={vessel} value={vessel}>{vessel}</option>)}
          </select>
        </label>
        <label className="forecast-field">
          <span>Commodity</span>
          <select aria-label="Commodity" value={selection.commodity} disabled={!ready} onChange={(event) => onChange({ ...selection, commodity: event.target.value })}>
            {!ready && <option value={selection.commodity}>{capabilitiesLoading ? 'Loading commodities…' : 'Unavailable'}</option>}
            {commodityOptions.map((commodity) => <option key={commodity} value={commodity}>{commodity.replaceAll('_', ' ')}</option>)}
          </select>
        </label>
        <label className="forecast-field">
          <span>Forecast origin date</span>
          <input aria-label="Forecast origin date" type="date"
            min={capabilities?.earliestObservationDate} max={capabilities?.latestObservationDate}
            disabled={!ready} value={selection.originDate}
            onChange={(event) => onChange({ ...selection, originDate: event.target.value })} />
          <small>{capabilities ? `Research observations: ${capabilities.earliestObservationDate} – ${capabilities.latestObservationDate}; earlier origins may lack feature history` : 'Waiting for backend date bounds'}</small>
        </label>
        <label className="forecast-field">
          <span>Forecast horizon</span>
          <select aria-label="Forecast horizon" value={selection.horizonDays} disabled={!ready} onChange={(event) => onChange({ ...selection, horizonDays: Number(event.target.value) })}>
            {!ready && <option value={selection.horizonDays}>{capabilitiesLoading ? 'Loading horizons…' : 'Unavailable'}</option>}
            {horizons.map((horizon) => <option key={horizon} value={horizon}>{horizon} days</option>)}
          </select>
        </label>
      </div>
      <div className="history-filter-panel" aria-label="Historical observation filters">
        <div>
          <p className="forecast-eyebrow">HISTORICAL OBSERVATIONS</p>
          <p className="history-filter-help">History ends at the selected forecast origin to prevent future-data leakage.</p>
        </div>
        <label className="forecast-field">
          <span>History start date</span>
          <input aria-label="History start date" type="date" min={capabilities?.earliestObservationDate}
            max={historyEndDate} disabled={!ready} value={historyStartDate}
            onChange={(event) => onHistoryRangeChange(event.target.value, historyEndDate)} />
        </label>
        <label className="forecast-field">
          <span>History end date</span>
          <input aria-label="History end date" type="date" min={historyStartDate}
            max={selection.originDate || capabilities?.latestObservationDate} disabled={!ready} value={historyEndDate}
            onChange={(event) => onHistoryRangeChange(historyStartDate, event.target.value)} />
        </label>
        <label className="forecast-field">
          <span>Historical source</span>
          <select aria-label="Historical source" value={historySource} disabled={!ready}
            onChange={(event) => onHistorySourceChange(event.target.value as HistoricalSource)}>
            <option value="research_csv">Checksummed research CSV</option>
            <option value="database">PostgreSQL (read-only)</option>
          </select>
        </label>
      </div>
      {capabilitiesError && <div className="forecast-api-error" role="alert">
        <span>{capabilitiesError}</span>
        <button className="forecast-secondary-button" type="button" onClick={onRetryCapabilities}>Retry capabilities</button>
      </div>}
      {ready && !supported && <p className="forecast-validation" role="alert">Choose a route, vessel class, and commodity combination supported by the loaded model.</p>}
      {ready && !validDate && <p className="forecast-validation" role="alert">Choose an origin date within the available research observation range.</p>}
      <div className="forecast-controls-footer">
        <div className="forecast-api-note"><span className={`availability-dot ${ready ? 'available' : 'unavailable'}`} />
          {capabilitiesLoading ? 'Checking forecast service…' : ready ? 'Frozen forecast service available · synthetic research data' : 'Forecast service unavailable'}
        </div>
        <div className="forecast-actions">
          <button className="forecast-secondary-button" type="button" onClick={onReset}><RotateCcw size={15} aria-hidden="true" /> Reset filters</button>
          <button className="forecast-primary-button" type="button" disabled={!canGenerate} onClick={onGenerate}>
            <Sparkles size={15} aria-hidden="true" /> {generating ? 'Generating…' : 'Generate Forecast'}
          </button>
        </div>
      </div>
    </section>
  )
}
