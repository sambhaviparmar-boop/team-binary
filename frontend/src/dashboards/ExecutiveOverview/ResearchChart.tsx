import { useMemo, useState } from 'react'
import type { Data, Layout } from 'plotly.js'
import { Plot } from '../../components/Plot'
import { nextBucket } from './analytics'
import type { Period } from './analytics'

interface Point { date: string; rate: number; count: number; start: string; end: string; days: number; bdi: number | null; bpi: number | null }
export function ResearchChart({ trend, single, research, period }: { trend: Point[]; single: boolean; research: boolean; period: Period }) {
  const [compare, setCompare] = useState(false)
  const indexed = compare && !research && trend.length > 0 && trend.every(p => p.bdi != null && p.bpi != null && p.bdi > 0 && p.bpi > 0 && p.rate > 0)
    && Number.isFinite(trend[0].rate) && Number.isFinite(trend[0].bdi!) && Number.isFinite(trend[0].bpi!)
  const name = (single ? 'Scenario' : 'Selected scenarios') + ' · ' + period + ' mean'
  const data = useMemo<Data[]>(() => {
    const x: string[] = [], y: (number | null)[] = [], text: string[] = []
    trend.forEach((p, i) => {
      if (i && nextBucket(trend[i - 1].date, period) !== p.date) {
        x.push(nextBucket(trend[i - 1].date, period)); y.push(null); text.push('')
      }
      x.push(p.date); y.push(p.rate); text.push(p.start + ' – ' + p.end + '<br>' + p.count + ' observations · ' + p.days + ' observed days')
    })
    if (indexed) {
      const series = [
        { key: 'rate', label: 'Freight', color: '#087f82' },
        { key: 'bdi', label: 'BDI proxy', color: '#644781' },
        { key: 'bpi', label: 'BPI proxy', color: '#965818' },
      ] as const
      const lookup = new Map(trend.map(p => [p.date, p]))
      return series.map(({key, label, color}) => ({
        type: 'scatter', mode: 'lines+markers', name: label, x, connectgaps: false,
        y: x.map(date => lookup.has(date) ? 100 * lookup.get(date)![key]! / trend[0][key]! : null),
        line: { color }, marker: { size: 4 }, text,
        hovertemplate: '%{text}<br>%{y:.2f} (first bucket = 100)<extra>' + label + '</extra>',
      }))
    }
    return [{ type: 'scatter', mode: trend.length > 150 ? 'lines' : 'lines+markers', x, y, text, name, connectgaps: false,
      line: { color: '#087f82', width: 2 }, marker: { size: 5 },
      hovertemplate: '%{text}<br>%{y:.3f} USD/DMT<extra>' + (research ? 'Unapproved research' : 'Synthetic benchmark') + '</extra>' }]
  }, [trend, name, research, period, indexed])
  const layout = useMemo<Partial<Layout>>(() => ({
    height: 300, margin: { t: 20, r: 15, b: 60, l: 56 }, dragmode: 'zoom',
    showlegend: true, legend: { orientation: 'h', y: -0.17 }, font: { color: '#43586d', size: 11 },
    xaxis: { type: 'date', showgrid: false }, yaxis: { title: { text: indexed ? 'First bucket = 100' : 'USD/DMT' }, gridcolor: '#e3e9ee' },
  }), [indexed])
  return <>{!research && trend.length > 0 && trend.every(p => p.bdi != null && p.bpi != null) &&
    <label className="eo-analytics-tools"><input type="checkbox" checked={indexed} onChange={e => setCompare(e.target.checked)} />Compare synthetic freight, BDI and BPI (first bucket = 100)</label>}
    <Plot data={data} layout={layout} dates={trend} label={(indexed ? 'Indexed freight and synthetic BDI and BPI proxies; first displayed bucket equals 100.' : name + ' freight trend in USD/DMT.') + ' Expand View accessible data for underlying values.'} /></>
}
