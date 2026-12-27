import { downloadCsv } from './analytics'
import type { ForecastOverviewResponse, ScenarioForecast } from './overviewApi'
import type { ResearchForecast, ResearchPayload } from './researchApi'
import type { OptimizationInput, OptimizationResult } from './optimizationApi'
type Cell = string | number | null
export function forecastRows(data: ForecastOverviewResponse, row: ScenarioForecast): Cell[][] {
  const p=data.provenance
  return [
    ['forecast_id','scenario_route','vessel','commodity','origin','observation_cutoff','target','horizon_days','q10','q50','q90','unit','source','classification','mode','operational_ready','read_at_utc','stale','model_version','model_checksum','calibration_checksum','input_checksum','warnings','evaluation_scope'],
    [row.forecast_id,row.route_id,row.vessel_class,row.commodity,row.forecast_origin,row.observation_cutoff,row.target_date,row.horizon_days,row.q10,row.q50,row.q90,row.rate_unit,p.source,p.classification,p.mode,'false',p.read_at_utc,String(p.stale),p.model_version,p.model_checksum,p.calibration_checksum,p.input_snapshot_checksum,p.warnings.join(' | '),data.evaluation.scope_note],
  ]
}
export function researchForecastRows(data: ResearchPayload, row: ResearchForecast): Cell[][] {
  return [
    ['forecast_id','route','vessel','commodity','origin','observation_cutoff','target','horizon_days','q10','q50','q90','unit','source','classification','operational_ready','decision_cutoff','read_at_utc','available_at','generated_at','eligibility_cutoff','current_planning_eligible','stale','model_version','model_checksum','publication_manifest','projection_verified','warnings'],
    [row.forecast_id,row.route_id,row.vessel_class,row.commodity,row.forecast_origin,row.observation_cutoff,row.target_date,row.horizon_days,row.q10,row.q50,row.q90,'USD/DMT',data.source,data.classification,'false',data.decision_cutoff,data.read_at_utc,row.available_at,row.generated_at_utc,row.eligibility_cutoff,String(row.current_planning_eligible),String(data.stale),row.model_version,row.model_checksum,row.manifest_sha256,String(row.projection_verified),data.warnings.join(' | ')],
  ]
}
export function optimizationRows(data: OptimizationResult, request: OptimizationInput): Cell[][] {
  const rows: Cell[][]=[['section','field','value','unit_or_note']]
  const add=(section:string,field:string,value:Cell,note='')=>rows.push([section,field,value,note])
  for(const [key,value] of Object.entries(request)) add('request',key,Array.isArray(value)?value.join('; '):value)
  add('result','classification',data.classification)
  add('result','operational_ready','false')
  add('result','mode',data.mode)
  add('result','status',data.status)
  add('result','selected_vessel',data.selected_candidate?.vessel_class??null,'Unavailable when no verified feasible recommendation')
  add('result','total_cost',data.selected_candidate?.total_cost??null,'USD')
  for(const c of data.candidate_costs){
    const rejected=data.rejected_candidates.find(r=>r.candidate_id===c.candidate_id)
    add(c.candidate_id,'feasibility',rejected?.feasibility.status??'Feasible')
    const feasibility = rejected?.feasibility as unknown as Record<string,unknown> | undefined
    const constraints = feasibility?.constraints
    const reasons = Array.isArray(constraints) ? constraints.flatMap(item =>
      item && typeof item==='object' && typeof item.rejection_reason==='string' ? [item.rejection_reason] : []) : []
    add(c.candidate_id,'rejection_reason',[...reasons, ...(rejected?.cost_error?[rejected.cost_error]:[])].join(' | ')||null,
      rejected?'Unavailable if no detailed rejection reason was supplied':'Not rejected')
    add(c.candidate_id,'total_cost',c.cost_breakdown?.total_amount??null,'USD; unavailable for uncosted candidates')
    for(const line of c.cost_breakdown?.lines??[]) {
      add(c.candidate_id,line.cost_code,line.amount,line.currency+(line.included_in_freight?' included in freight':''))
      add(c.candidate_id,line.cost_code+'_quantity',line.quantity,line.quantity_unit)
      add(c.candidate_id,line.cost_code+'_rate',line.unit_rate,line.rate_unit)
    }
  }
  add('verification','oracle_verified',String(data.oracle_verified))
  for(const [key,value] of Object.entries(data.solver)) add('solver',key,value)
  add('provenance','forecast',JSON.stringify(data.forecast_provenance))
  add('provenance','configuration',JSON.stringify(data.configuration_provenance))
  add('savings','absolute',null,data.savings.reason)
  add('savings','percentage',null,data.savings.reason)
  for(const warning of data.warnings)add('warning','research_limitation',warning)
  return rows
}
export function exportRows(name:string,rows:Cell[][]){downloadCsv(name+'.csv',rows)}
export function printExecutiveReport() {
  const page=document.querySelector('.eo-page')
  if(!page)return
  const details=Array.from(page.querySelectorAll('details'))
  const opened=details.map(d=>d.open)
  details.forEach(d=>{d.open=true})
  const restore=()=>{details.forEach((d,i)=>{d.open=opened[i]});window.removeEventListener('afterprint',restore)}
  window.addEventListener('afterprint',restore)
  // React detail tables mount on toggle; wait for that render before printing.
  window.setTimeout(()=>{
    if(document.querySelector('.eo-page')!==page || page.querySelector('.eo-report-actions button')?.hasAttribute('disabled')) {
      restore()
      return
    }
    try{window.print()}catch{restore()}
  },100)
}
