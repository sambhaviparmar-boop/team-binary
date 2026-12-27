import { CartesianGrid, ComposedChart, ErrorBar, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { FreightChartPoint } from '../../types/forecast-types'

type Props = {
  points: readonly FreightChartPoint[]
  loading?: boolean
  rateUnit?: string
  originDate?: string
  sourceLabel?: string
  dataClassification?: string
}

const formatDate = (value: string) => {
  const date = new Date(`${value}T00:00:00Z`)
  return Number.isNaN(date.valueOf()) ? value : new Intl.DateTimeFormat('en', { month: 'short', year: '2-digit', timeZone: 'UTC' }).format(date)
}

export function FreightTrendChart({ points, loading = false, rateUnit = 'USD/DMT', originDate, sourceLabel, dataClassification }: Props) {
  const hasSeries = points.some((point) => [point.observedRate, point.forecastMedian].some((value) => typeof value === 'number' && Number.isFinite(value)))
  const historicalCount = points.filter((point) => typeof point.observedRate === 'number').length

  return (
    <section className="forecast-panel chart-panel" aria-labelledby="freight-chart-title">
      <div className="forecast-panel-heading chart-heading">
        <div><p className="forecast-eyebrow">OBSERVED HISTORY & HORIZON TARGET</p><h2 id="freight-chart-title">Freight rate outlook</h2></div>
        <span className="chart-unit">Rate · {rateUnit}</span>
      </div>
      {loading ? (
        <div className="chart-state" role="status"><span className="loading-bar" /><span>Loading freight-rate observations…</span></div>
      ) : !hasSeries ? (
        <div className="chart-state chart-empty" role="status">
          <span className="empty-chart-icon" aria-hidden="true">—</span>
          <strong>No freight-rate series loaded</strong>
          <span>Select a supported scenario and historical source to load actual observations.</span>
          <small>No daily forecast curve or interpolated confidence band is implied.</small>
        </div>
      ) : (
        <div className="freight-chart-wrap" role="img" aria-label={`Historical observations and single forecast target in ${rateUnit}`}>
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={[...points]} margin={{ top: 14, right: 12, bottom: 4, left: 4 }}>
              <CartesianGrid stroke="#e8eef2" vertical={false} />
              <XAxis dataKey="date" tickFormatter={formatDate} tickLine={false} axisLine={false} minTickGap={28} />
              <YAxis tickFormatter={(value: number) => `$${value}`} tickLine={false} axisLine={false} width={54} />
              <Tooltip formatter={(value, name) => value === null || value === undefined || !Number.isFinite(Number(value))
                ? ['Not available', name]
                : [`${Number(value).toFixed(2)} ${rateUnit}`, name]} labelFormatter={(label) => String(label)} />
              <Legend verticalAlign="top" height={34} />
              {originDate && points.some((point) => point.date === originDate) && <ReferenceLine x={originDate} stroke="#869aa5" strokeDasharray="4 4" label={{ value: 'Forecast origin', fill: '#526b78', fontSize: 9, position: 'insideTopRight' }} />}
              <Line dataKey="observedRate" name="Historical observed" type="monotone" stroke="#536d7a" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
              <Line dataKey="forecastMedian" name="Forecast Q50 · target date" type="linear" stroke="#087f83" strokeWidth={0} dot={{ r: 5, fill: '#087f83', stroke: '#fff', strokeWidth: 2 }} activeDot={{ r: 6 }} connectNulls={false} isAnimationActive={false}>
                <ErrorBar dataKey="forecastInterval" direction="y" width={8} stroke="#138d8b" strokeWidth={2} />
              </Line>
            </ComposedChart>
          </ResponsiveContainer>
          <ul className="sr-only">
            {points.map((point) => <li key={point.date}>
              {point.date}: {typeof point.observedRate === 'number' ? `historical observed ${point.observedRate.toFixed(2)}` : 'no observed freight rate'}
              {typeof point.forecastMedian === 'number' && point.forecastInterval
                ? `; forecast Q50 ${point.forecastMedian.toFixed(2)}, Q10 ${ (point.forecastMedian - point.forecastInterval[0]).toFixed(2)}, Q90 ${(point.forecastMedian + point.forecastInterval[1]).toFixed(2)}` : ''} {rateUnit}
            </li>)}
          </ul>
        </div>
      )}
      <p className="chart-source-note">
        {sourceLabel ? `${sourceLabel} · ${dataClassification ?? 'classification unavailable'} · ${historicalCount.toLocaleString()} actual observations.` : 'Historical observations are not loaded.'}
        {originDate ? ` History is cut off at the selected forecast origin (${originDate}); the future target is shown only when its forecast matches the current controls.` : ''}
        {' '}Q10–Q90 appears only as an interval marker at the actual target date; no values are interpolated.
      </p>
    </section>
  )
}
