import type { ForecastMetrics, HorizonPerformance } from '../../types/forecast-types'

type Props = { evidence?: ForecastMetrics; metrics?: readonly HorizonPerformance[]; loading?: boolean; error?: string | null }

const metricRows: { label: string; key: keyof Omit<HorizonPerformance, 'horizonDays' | 'rows'>; unit: string }[] = [
  { label: 'Q10 pinball loss', key: 'q10Pinball', unit: 'USD/DMT' },
  { label: 'Q50 pinball loss', key: 'q50Pinball', unit: 'USD/DMT' },
  { label: 'Q90 pinball loss', key: 'q90Pinball', unit: 'USD/DMT' },
  { label: 'Q50 MAE', key: 'mae', unit: 'USD/DMT' },
  { label: 'Q50 RMSE', key: 'rmse', unit: 'USD/DMT' },
  { label: 'Q50 MAPE', key: 'mape', unit: '%' },
  { label: 'Q10–Q90 interval coverage', key: 'intervalCoverage', unit: '%' },
  { label: 'Average interval width', key: 'intervalWidth', unit: 'USD/DMT' },
]

function display(value: number | null, unit: string) {
  return value === null || !Number.isFinite(value) ? 'Not available' : `${value.toFixed(2)} ${unit}`
}

export function ModelPerformance({ evidence, metrics = evidence?.metrics ?? [], loading = false, error = null }: Props) {
  const day30 = metrics.find((item) => item.horizonDays === 30)
  const day60 = metrics.find((item) => item.horizonDays === 60)
  return (
    <section className="forecast-panel performance-panel" aria-labelledby="model-performance-title">
      <div className="forecast-panel-heading">
        <div><p className="forecast-eyebrow">HISTORICAL EVALUATION · NOT LIVE ACCURACY</p><h2 id="model-performance-title">Model performance</h2></div>
        <span className="forecast-source-tag">{evidence ? `Synthetic 2025 test · ${evidence.modelSegment.replace('_', ' ')}` : 'Verified artifact metrics'}</span>
      </div>
      <p className="performance-context">{loading ? 'Loading verified historical evaluation…' : error ? `Evaluation metrics unavailable: ${error}` : evidence ? `${evidence.modelIdentifier} · ${evidence.evaluationSplit} · ${evidence.evaluationStartDate} to ${evidence.evaluationEndDate} · rows: ${day30?.rows?.toLocaleString() ?? 'Not available'} (30d), ${day60?.rows?.toLocaleString() ?? 'Not available'} (60d).` : `Verified metrics artifact not loaded. rows: ${day30?.rows?.toLocaleString() ?? 'Not available'} (30d), ${day60?.rows?.toLocaleString() ?? 'Not available'} (60d).`}</p>
      <div className="performance-table-wrap">
        <table className="performance-table">
          <thead><tr><th scope="col">Metric</th><th scope="col">30-day</th><th scope="col">60-day</th></tr></thead>
          <tbody>{metricRows.map((row) => (
            <tr key={row.key}>
              <th scope="row">{row.label}</th>
              <td>{display(day30?.[row.key] ?? null, row.unit)}</td>
              <td>{display(day60?.[row.key] ?? null, row.unit)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <p className="performance-footnote">{evidence ? `Source: ${evidence.sourceArtifact}. ${evidence.dataClassification} research test results are not commercial performance or live accuracy. The table is not the experimental 1–60-day candidate.` : 'Only metrics returned with verified artifact provenance are shown; missing metrics are not converted to zero.'}</p>
    </section>
  )
}
