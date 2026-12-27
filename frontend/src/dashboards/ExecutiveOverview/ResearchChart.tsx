import { useMemo } from 'react'
import type { Data, Layout } from 'plotly.js'
import { Plot } from '../../components/Plot'

export function ResearchChart({ trend, single, research = false }: { trend: { date: string; rate: number }[]; single: boolean; research?: boolean }) {
  const data = useMemo<Data[]>(() => [{
    type: 'scatter', mode: 'lines+markers', x: trend.map(row => row.date), y: trend.map(row => row.rate),
    name: `${single ? 'Selected series' : 'Cross-series'} ${research ? 'daily' : 'monthly'} mean`,
    line: { color: '#078b90', width: 3 }, marker: { size: 6, color: '#fff', line: { color: '#078b90', width: 2 } },
    hovertemplate: `%{x|%d %b %Y}<br>%{y:.2f} USD/DMT<extra>${research ? 'Unapproved synthetic research' : 'Synthetic historical benchmark'}</extra>`,
  }], [trend, single, research])
  const layout = useMemo<Partial<Layout>>(() => ({
    height: 280, margin: { t: 24, r: 18, b: 42, l: 54 },
    font: { family: 'Inter, ui-sans-serif, system-ui, sans-serif', color: '#65758a', size: 11 },
    paper_bgcolor: 'transparent', plot_bgcolor: 'transparent', showlegend: false,
    xaxis: { type: 'date', tickformat: '%b %Y', showgrid: false, zeroline: false, fixedrange: true },
    yaxis: { title: { text: 'USD/DMT', font: { size: 10 } }, gridcolor: '#edf1f5', zeroline: false, fixedrange: true, tickformat: '.1f' },
  }), [])
  return <Plot data={data} layout={layout} label={`${research ? 'Unapproved synthetic research daily' : 'Synthetic historical benchmark monthly'} freight trend in USD/DMT. ${trend.length} points. First: ${trend[0]?.date ?? 'none'}; last: ${trend.at(-1)?.date ?? 'none'}. Expand View accessible data for all values.`} />
}
