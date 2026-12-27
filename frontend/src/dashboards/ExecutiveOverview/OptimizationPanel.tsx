import { CompletionActivity, OptimizationExplanation } from './EvidenceSummary'
import { ReportActions } from './ReportActions'
import { optimizationRows } from './reportExport'
import { useState } from 'react'
import type { OverviewSource } from './researchApi'
import type { OptimizationInput } from './optimizationApi'
import { useOptimization } from './useOptimization'
const initial={quantity:'10000',basis:'WMT',moisture:'10',commodity:'thermal_coal',origin:'2026-01-01',planning:'2026-01-01T06:30',horizon:'30',baseline:'B0',vessels:['Supramax','Panamax','Capesize']}
export function OptimizationPanel({source,eligible=true,archive}:{source:OverviewSource;eligible?:boolean;archive?:{origin:string;planning:string}}) {
  const defaults={...initial,...(archive?{origin:archive.origin,planning:archive.planning.replace(/Z$/, '')}:{})}
  const [form,setForm]=useState(defaults)
  const state=useOptimization()
  function update(key:string,value:string|string[]){state.clear();setForm(f=>({...f,[key]:value}))}
  const moisture=form.moisture===''?null:Number(form.moisture)
  const planning=Date.parse(form.planning+'Z')
  const planningDay=Number.isFinite(planning)?new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(planning)):''
  const valid=eligible&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?$/.test(form.planning)&&
    Number.isFinite(planning)&&new Date(planning).toISOString().slice(0,10)===form.planning.slice(0,10)&&Number(form.quantity)>0&&Number.isFinite(Number(form.quantity))&&
    (form.basis==='DMT'||moisture!==null)&&
    (moisture===null||Number.isFinite(moisture)&&moisture>=0&&moisture<100)&&
    form.origin>='2026-01-01'&&form.origin<='2027-12-31'&&planningDay===form.origin&&planning<=Date.now()&&form.vessels.length>0
  function requestSnapshot():OptimizationInput {
    return {source,planning_timestamp:form.planning+'Z',forecast_origin:form.origin,
      horizon_days:Number(form.horizon) as 30|60,route_id:'AUS-HYD-PRD',commodity:form.commodity as OptimizationInput['commodity'],
      quantity_tonnes:Number(form.quantity),weight_basis:form.basis as 'WMT'|'DMT',moisture_percent:moisture,
      allowed_candidates:form.vessels,baseline_policy:form.baseline as 'B0'|'B1'}
  }
  function run(){
    if(!valid)return
    const request=requestSnapshot()
    void state.run(request)
  }
  const result=state.data,selected=result?.selected_candidate
  return <section className="eo-panel eo-optimization">
    <CompletionActivity response={result} ready={!!result&&!state.loading} source={source} action="Research optimization request" evidenceLabel="Planning timestamp" status={'Completed; '+(result?.status??'unavailable')} evidenceAt={result?.forecast_provenance.planning_timestamp} /><header className="eo-panel-head"><div><h2>Research optimization</h2><p>Paradip direct shipping · {source} · USD</p></div></header>
    <p className="eo-stale">Synthetic retrospective research only. Not approved for operations. Q50 prices freight; Q10/Q90 are uncertain outcomes. Savings require a comparable baseline.</p>
    {!eligible&&<p role="status">Select all routes or Paradip to enable this research scenario.</p>}
    <ReportActions kind="optimization" disabled={!state.data || state.loading} rows={()=>state.data?optimizationRows(state.data,requestSnapshot()):[]} />
    <p className="eo-print-context">Optimization inputs: {JSON.stringify(form)} · Source: {source}</p>
    <form onSubmit={e=>{e.preventDefault();run()}} aria-label="Research optimization controls">
      <div className="eo-optimization-fields">
        <label>Cargo quantity (tonnes)<input type="number" min="0.001" step="any" required value={form.quantity} onChange={e=>update('quantity',e.target.value)}/></label>
        <label>Cargo basis<select value={form.basis} onChange={e=>update('basis',e.target.value)}><option>WMT</option><option>DMT</option></select></label>
        <label>Moisture (%)<input type="number" min="0" max="99.999" step="any" required={form.basis==='WMT'} value={form.moisture} onChange={e=>update('moisture',e.target.value)}/></label>
        <label>Optimization commodity<select value={form.commodity} onChange={e=>update('commodity',e.target.value)}><option value="thermal_coal">Thermal coal</option><option value="coking_coal">Coking coal</option></select></label>
        <label>Optimization origin<input type="date" required min="2026-01-01" max={source==='rolling_research'?'2027-12-31':'2026-01-01'} value={form.origin} onChange={e=>update('origin',e.target.value)}/></label>
        <label>Original planning timestamp (UTC)<input type="text" placeholder="YYYY-MM-DDTHH:mm:ss.ffffff" required value={form.planning} onChange={e=>update('planning',e.target.value)}/></label>
        <label>Optimization horizon<select value={form.horizon} onChange={e=>update('horizon',e.target.value)}><option value="30">30 days</option><option value="60">60 days</option></select></label>
        <label>Baseline policy<select value={form.baseline} onChange={e=>update('baseline',e.target.value)}><option>B0</option><option>B1</option></select></label>
      </div>
      <fieldset><legend>Candidate vessels</legend>{initial.vessels.map(v=><label key={v}><input type="checkbox" checked={form.vessels.includes(v)} onChange={e=>update('vessels',e.target.checked?[...form.vessels,v]:form.vessels.filter(x=>x!==v))}/>{v}</label>)}</fieldset>
      <p className="eo-panel-note">Source follows the dashboard selector. Configuration is valid in 2026–2027; historical benchmark inputs support origin 2026-01-01. Archived replay requires the original eligible publication timestamp.</p>
      <div className="eo-analytics-tools"><button className="fiq-button primary" disabled={!valid||state.loading}>Run Optimization</button>
      <button type="button" className="fiq-button" onClick={()=>{state.clear();setForm(defaults)}}>Reset Optimization</button>
      <button type="button" className="fiq-button" disabled={!state.loading} onClick={state.clear}>Cancel Optimization</button></div>
      {!valid&&<p role="status">Check positive cargo, moisture, candidates and a planning day matching the origin in Asia/Kolkata.</p>}
    </form>
    {!result&&<p className="eo-print-context">Optimization result unavailable for the current inputs. Run and verify optimization before exporting its result.</p>}
    {state.loading&&<p role="status" aria-busy="true">Loading verified research optimization. Previous results are hidden.</p>}
    {state.error&&<p role="alert">{state.error}</p>}
    {result&&<div aria-live="polite">
      <h3>{selected?'Selected '+selected.vessel_class:'No recommendation · '+result.status}</h3>
      {selected&&<><p>Optimized total: <strong>{selected.total_cost.toLocaleString('en-US',{style:'currency',currency:'USD'})}</strong></p>
      <div className="eo-table-wrap" tabIndex={0}><table className="eo-port-table"><caption>Selected cost breakdown</caption><thead><tr>{['Charge','Quantity','Rate','Amount USD'].map(h=><th scope="col" key={h}>{h}</th>)}</tr></thead><tbody>{selected.cost_breakdown.lines.map((l,i)=><tr key={i}><th scope="row">{l.cost_code}</th><td>{l.quantity} {l.quantity_unit}</td><td>{l.unit_rate.toFixed(4)} {l.rate_unit}</td><td>{l.amount.toFixed(2)}{l.included_in_freight?' (included in freight)':''}</td></tr>)}</tbody></table></div></>}
      <OptimizationExplanation result={result} />
      <p>Savings unavailable — {result.savings.reason}</p>
      <div className="eo-table-wrap" tabIndex={0}><table className="eo-port-table"><caption>Candidate comparison and feasibility</caption><thead><tr><th scope="col">Candidate</th><th scope="col">Cost USD</th><th scope="col">Feasibility</th></tr></thead><tbody>{result.candidate_costs.map(c=><tr key={c.candidate_id}><th scope="row">{c.candidate_id}</th><td>{c.cost_breakdown?.total_amount.toFixed(2)??'Unavailable'}</td><td>{result.rejected_candidates.find(r=>r.candidate_id===c.candidate_id)?.feasibility.status??'Feasible'}</td></tr>)}</tbody></table></div>
      {result.rejected_candidates.map(r=><p key={r.candidate_id}>{r.vessel_class}: {r.feasibility.status}{r.cost_error?' · '+r.cost_error:''}</p>)}
      <p>Solver {result.solver.name} · {result.status} · oracle verified · gap {result.solver.gap??'Unavailable'} · {result.solver.duration_seconds.toFixed(3)} s</p>
      <details><summary>Optimization provenance and uncertainty</summary><pre>{JSON.stringify({forecast:result.forecast_provenance,configuration:result.configuration_provenance},null,2)}</pre></details>
      {result.warnings.map(w=><p className="eo-panel-note" key={w}>{w}</p>)}
    </div>}
  </section>
}
