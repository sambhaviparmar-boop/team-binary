import { Download, History, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import type { ForecastResult, ForecastRunFilters } from '../../types/forecast-types'

type Props = {
  records: readonly ForecastResult[]
  total: number
  limit: number
  offset: number
  filters: ForecastRunFilters
  loading: boolean
  error: string | null
  unsaved: ForecastResult | null
  exporting: 'filtered' | 'complete' | null
  onFiltersChange: (filters: ForecastRunFilters) => void
  onPageChange: (offset: number) => void
  onRefresh: () => void
  onRestore: (record: ForecastResult) => void
  onExport: (kind: 'filtered' | 'complete') => Promise<number>
}

export function ForecastHistory({ records, total, limit, offset, filters, loading, error, unsaved, exporting, onFiltersChange, onPageChange, onRefresh, onRestore, onExport }: Props) {
  const [detailId, setDetailId] = useState<string | null>(null)
  const [exportStatus, setExportStatus] = useState('')
  const detail = records.find((item) => item.requestId === detailId)
  const update = (field: keyof ForecastRunFilters, value: string) => onFiltersChange({ ...filters, [field]: value || undefined })

  async function startExport(kind: 'filtered' | 'complete') {
    try {
      const count = await onExport(kind)
      setExportStatus(`${count} saved ${count === 1 ? 'forecast' : 'forecasts'} exported from ${kind} history.`)
    } catch (error) {
      setExportStatus(error instanceof Error ? error.message : 'Saved forecast CSV download could not be started. Retry the export.')
    }
  }

  return (
    <section className="forecast-panel history-panel" aria-labelledby="forecast-history-title">
      <div className="forecast-panel-heading">
        <div><p className="forecast-eyebrow">SERVER-SAVED · RESEARCH DEMO HISTORY</p><h2 id="forecast-history-title">Forecast history</h2></div>
        <div className="history-export-actions">
          <button className="forecast-secondary-button" type="button" disabled={!total || Boolean(exporting)} onClick={() => startExport('filtered')}><Download size={15} aria-hidden="true" /> Export filtered</button>
          <button className="forecast-secondary-button" type="button" disabled={!total || Boolean(exporting)} onClick={() => startExport('complete')}><Download size={15} aria-hidden="true" /> Export all (≤1,000)</button>
          <button className="forecast-secondary-button" type="button" disabled={loading} onClick={onRefresh}><RefreshCw size={15} aria-hidden="true" /> Refresh</button>
        </div>
      </div>
      <div className="session-history-filters">
        <label className="forecast-field">Route<input aria-label="Saved history route filter" value={filters.routeId ?? ''} onChange={(event) => update('routeId', event.target.value)} placeholder="All routes" /></label>
        <label className="forecast-field">Vessel class<input aria-label="Saved history vessel filter" value={filters.vesselClass ?? ''} onChange={(event) => update('vesselClass', event.target.value)} placeholder="All vessels" /></label>
        <label className="forecast-field">Commodity<input aria-label="Saved history commodity filter" value={filters.commodity ?? ''} onChange={(event) => update('commodity', event.target.value)} placeholder="All commodities" /></label>
        <label className="forecast-field">Horizon<select aria-label="Saved history horizon filter" value={filters.horizonDays ?? ''} onChange={(event) => update('horizonDays', event.target.value)}><option value="">All horizons</option><option value="30">30 days</option><option value="60">60 days</option></select></label>
        <label className="forecast-field">Forecast origin<input type="date" aria-label="Saved history origin filter" value={filters.originDate ?? ''} onChange={(event) => update('originDate', event.target.value)} /></label>
        <label className="forecast-field">Generated from<input type="date" aria-label="Saved history generated from" value={filters.generatedFrom ?? ''} onChange={(event) => update('generatedFrom', event.target.value)} /></label>
        <label className="forecast-field">Generated through<input type="date" aria-label="Saved history generated through" value={filters.generatedTo ?? ''} onChange={(event) => update('generatedTo', event.target.value)} /></label>
      </div>
      {unsaved && <div className="forecast-request-error" role="status">
        <span><strong>Forecast not saved.</strong> {unsaved.persistenceError ?? 'Permanent history is unavailable.'} Forecast ID {unsaved.requestId}.</span>
        <button className="forecast-secondary-button" type="button" onClick={() => onRestore(unsaved)} disabled={!unsaved.idempotencyKey}>Retry save</button>
      </div>}
      {loading && <p className="forecast-request-state" role="status">Loading saved forecasts…</p>}
      {error && <div className="forecast-request-error" role="alert"><span>{error}</span><button className="forecast-secondary-button" type="button" onClick={onRefresh}>Retry history</button></div>}
      {!loading && !error && records.length === 0 && <div className="history-empty" role="status"><History size={19} aria-hidden="true" /><strong>{total ? 'No forecasts match these filters' : 'No saved forecasts yet'}</strong><span>{total ? 'Adjust the filters to find saved forecast runs.' : 'A forecast appears here after PostgreSQL confirms it was saved.'}</span></div>}
      {records.length > 0 && <div className="history-table-wrap"><table className="history-table"><thead><tr><th>Generated · origin → target</th><th>Route · vessel · commodity</th><th>Horizon</th><th>Q10 / Q50 / Q90</th><th>Status / action</th></tr></thead><tbody>{records.map((item) => <tr key={item.requestId}>
        <td>{new Date(item.generatedAt).toLocaleString()}<small>Forecast ID {item.requestId}</small><small>{item.originDate} → {item.targetDate}</small></td>
        <td>{item.routeId}<small>{item.vesselClass} · {item.commodity.replaceAll('_', ' ')}</small></td>
        <td>{item.horizonDays} days</td>
        <td>{item.q10.toFixed(2)} / {item.q50.toFixed(2)} / {item.q90.toFixed(2)} {item.rateUnit}</td>
        <td><span>Saved · {item.dataClassification}</span><button className="forecast-secondary-button" type="button" onClick={() => setDetailId(detailId === item.requestId ? null : item.requestId)}>{detailId === item.requestId ? 'Hide' : 'Details'}</button><button className="forecast-secondary-button" type="button" onClick={() => onRestore(item)}>Restore</button></td>
      </tr>)}</tbody></table></div>}
      {detail && <div className="history-detail" aria-live="polite">
        <strong>Forecast {detail.requestId}</strong><span>Model {detail.modelVersion} · SHA-256 {detail.modelSha256}</span>
        <span>Calibration {detail.calibrationProvenance} · {detail.calibrationSha256 ?? 'no checksum'}</span>
        <span>Feature cutoff {detail.latestObservationDate} · {detail.observationSource} · {detail.dataClassification} · {detail.rateUnit}</span>
      </div>}
      {total > 0 && <div className="history-pagination"><span>{offset + 1}–{Math.min(offset + records.length, total)} of {total} saved forecasts</span><div><button className="forecast-secondary-button" type="button" disabled={offset === 0 || loading} onClick={() => onPageChange(Math.max(0, offset - limit))}>Previous</button><button className="forecast-secondary-button" type="button" disabled={offset + limit >= total || loading} onClick={() => onPageChange(offset + limit)}>Next</button></div></div>}
      <p className="history-disabled-note">Persisted forecast results survive reloads. Exports use saved server records only; bulk export is capped at 1,000 forecasts per request.</p>
      {(exportStatus || exporting) && <p className="history-export-status" role="status">{exporting ? `Preparing ${exporting} saved forecast export…` : exportStatus}</p>}
    </section>
  )
}
