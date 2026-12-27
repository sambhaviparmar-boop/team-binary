import { useState } from 'react'
import { downloadCsv, peers } from './analytics'
import type { Cohort, Dimension } from './analytics'
import type { HistoricalSource } from './overviewApi'

export function CohortComparison({ rows, source, onSelect }: { rows: Cohort[]; source: HistoricalSource; onSelect: (row: Cohort) => void }) {
  const [dimension, setDimension] = useState<Dimension>('destination_port')
  const [matched, setMatched] = useState(false)
  const items = rows.map(row => ({row, matches: peers(row, rows, dimension).map(peer => peer[dimension])}))
    .filter(item => !matched || item.matches.length).sort((a,b) => a.row[dimension].localeCompare(b.row[dimension]))
  const exportRows = () => downloadCsv(source + '-cohorts.csv', [
    ['source','classification','comparison','route','origin','port','vessel','commodity','parcel_tonnes','start','end','records','mean','min','max','unit','matched_peers'],
    ...items.map(({row:r,matches}) => [source,'HISTORICAL_SYNTHETIC_BENCHMARK',dimension,r.route_id,r.origin_port,r.destination_port,r.vessel_class,r.commodity,r.cargo_tonnes,r.start,r.end,r.observation_count,r.average_rate,r.minimum,r.maximum,'USD/DMT',matches.join('; ')]),
  ])
  return <section className="eo-panel eo-port-panel"><header className="eo-panel-head"><div><h2>Freight comparisons</h2><p>Compare observed scenarios by destination, vessel or commodity.</p></div></header>
    <div className="eo-analytics-tools"><label>Compare by <select value={dimension} onChange={e => setDimension(e.target.value as Dimension)}><option value="destination_port">Destination port</option><option value="vessel_class">Vessel class</option><option value="commodity">Commodity</option></select></label>
    <label><input type="checkbox" checked={matched} onChange={e => setMatched(e.target.checked)}/> Matched only</label><button type="button" className="fiq-button" onClick={exportRows} disabled={!items.length}>Export comparisons CSV</button></div>
    <p className="eo-panel-note">Peers share the same observed dates, parcel size, origin and other scenario dimensions. Port comparisons span different lanes. Reduced parcels stay separate. Unmatched rows describe their own cohort only.</p>
    {items.length ? <div className="eo-table-wrap" tabIndex={0} aria-label="Scrollable cohort comparison"><table className="eo-port-table"><caption>Scenario rates in USD/DMT. Select a scenario to filter the dashboard.</caption><thead><tr>{['Scenario','Parcel (t)','Coverage','Records','Mean','Min – max','Comparable peers'].map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead><tbody>{items.map(({row:r,matches}) => <tr key={[r.route_id,r.vessel_class,r.commodity,r.cargo_tonnes].join('/')}><th scope="row"><button type="button" className="eo-text-link" onClick={() => onSelect(r)}>{r.destination_port} · {r.vessel_class} · {r.commodity}</button></th><td>{r.cargo_tonnes?.toLocaleString() ?? 'Unknown'}</td><td>{r.start} – {r.end}</td><td>{r.observation_count}</td><td>{r.average_rate.toFixed(2)}</td><td>{r.minimum.toFixed(2)} – {r.maximum.toFixed(2)}</td><td>{matches.join(', ') || 'Unmatched'}</td></tr>)}</tbody></table></div> : <p role="status">No comparable cohorts in this selection.</p>}
  </section>
}
