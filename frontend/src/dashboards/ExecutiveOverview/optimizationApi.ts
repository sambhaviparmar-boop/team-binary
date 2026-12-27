import type { OverviewSource } from './researchApi'
export interface OptimizationInput {
  source: OverviewSource; planning_timestamp: string; forecast_origin: string; horizon_days: 30 | 60
  route_id: 'AUS-HYD-PRD'; commodity: 'thermal_coal' | 'coking_coal'
  quantity_tonnes: number; weight_basis: 'WMT' | 'DMT'; moisture_percent: number | null
  allowed_candidates: string[]; baseline_policy: 'B0' | 'B1'
}
interface CostLine { cost_code: string; quantity: number; quantity_unit: string; unit_rate: number; rate_unit: string; amount: number; currency: 'USD'; included_in_freight: boolean }
interface Breakdown { lines: CostLine[]; total_amount: number; currency: 'USD' }
export interface OptimizationResult {
  classification: 'RESEARCH_ONLY_UNAPPROVED_SIMULATION'; operational_ready: false
  mode: 'retrospective_research_replay'; status: string; oracle_verified: true
  selected_candidate: { candidate_id: string; vessel_class: string; total_cost: number; currency: 'USD'; cost_breakdown: Breakdown } | null
  candidate_costs: {candidate_id: string; cost_breakdown: Breakdown | null}[]
  rejected_candidates: {candidate_id: string; vessel_class: string; feasibility: {status: string}; cost_error: string | null}[]
  solver: {name: string; version: string; duration_seconds: number; gap: number | null}
  forecast_provenance: {source: OverviewSource; planning_timestamp: string; availability_basis: string; forecasts: Record<string, unknown>[]}
  configuration_provenance: {version: string; manifest_sha256: string; freight_method: string}
  savings: {absolute_savings: null; percentage_savings: null; reason: string}
  warnings: string[]
}
const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object'
const number = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v >= 0
const hash = (v: unknown) => typeof v === 'string' && /^[a-f0-9]{64}$/.test(v)
function breakdown(v: unknown): v is Breakdown {
  return object(v) && v.currency === 'USD' && number(v.total_amount) && Array.isArray(v.lines) &&
    v.lines.length > 0 && v.lines.every(l => object(l) && ['cost_code','quantity_unit','rate_unit'].every(k=>typeof l[k]==='string') &&
      ['quantity','unit_rate','amount'].every(k=>number(l[k])) && l.currency === 'USD' && typeof l.included_in_freight === 'boolean') &&
    Math.abs(v.lines.reduce((sum,l)=>sum+(l.included_in_freight ? 0 : l.amount),0)-v.total_amount)<0.000001
}
export function validOptimization(v: unknown, request: OptimizationInput): v is OptimizationResult {
  if (!object(v) || v.classification!=='RESEARCH_ONLY_UNAPPROVED_SIMULATION' || v.operational_ready!==false ||
    v.mode!=='retrospective_research_replay' || v.oracle_verified!==true ||
    !['OPTIMAL','FEASIBLE','INFEASIBLE','NOT_SOLVED','SOLVER_UNAVAILABLE','INVALID_INPUT','INSUFFICIENT_DATA','UNSUPPORTED'].includes(String(v.status))) return false
  const p=v.forecast_provenance, c=v.configuration_provenance, solver=v.solver, savings=v.savings
  if (!object(p)||p.source!==request.source||typeof p.availability_basis!=='string'||typeof p.planning_timestamp!=='string' ||
      Date.parse(p.planning_timestamp)!==Date.parse(request.planning_timestamp)||!Array.isArray(p.forecasts)||
      p.forecasts.length!==request.allowed_candidates.length||!object(c)||c.version!=='1'||!hash(c.manifest_sha256)||typeof c.freight_method!=='string'||
      !object(solver)||typeof solver.name!=='string'||typeof solver.version!=='string'||!number(solver.duration_seconds)||
      !(solver.gap===null||number(solver.gap))||!object(savings)||savings.absolute_savings!==null||savings.percentage_savings!==null||
      typeof savings.reason!=='string'||!Array.isArray(v.warnings)||!v.warnings.every(w=>typeof w==='string')) return false
  const vessels=new Set<string>()
  for (const row of p.forecasts) {
    if (!object(row)||typeof row.vessel_class!=='string'||!request.allowed_candidates.includes(row.vessel_class)||vessels.has(row.vessel_class)||
      row.route_id!==request.route_id||row.commodity!==request.commodity||row.forecast_origin!==request.forecast_origin||
      row.horizon_days!==request.horizon_days||typeof row.target_date!=='string'||typeof row.observation_cutoff!=='string'||
      Date.parse(row.forecast_origin as string)-Date.parse(row.observation_cutoff)!==86400000||
      Date.parse(row.target_date)-Date.parse(request.forecast_origin)!==request.horizon_days*86400000||
      ![row.q10,row.q50,row.q90].every(x=>Number.isFinite(Number(x))&&Number(x)>0)||
      Number(row.q10)>Number(row.q50)||Number(row.q50)>Number(row.q90)) return false
    if(request.source==='rolling_research' && (typeof row.available_at!=='string'||Date.parse(row.available_at)>Date.parse(request.planning_timestamp))) return false
    vessels.add(row.vessel_class)
  }
  if (!Array.isArray(v.candidate_costs)||!v.candidate_costs.every(r=>object(r)&&typeof r.candidate_id==='string'&&(r.cost_breakdown===null||breakdown(r.cost_breakdown)))||
    !Array.isArray(v.rejected_candidates)||!v.rejected_candidates.every(r=>object(r)&&typeof r.candidate_id==='string'&&typeof r.vessel_class==='string'&&object(r.feasibility)&&typeof r.feasibility.status==='string'&&(r.cost_error===null||typeof r.cost_error==='string'))) return false
  if (request.source !== 'rolling_research' && !['model_checksum','calibration_checksum','input_snapshot_checksum'].every(k=>hash(p[k]))) return false
  if (request.source === 'rolling_research' && (p.integrity!=='verified'||!hash(p.manifest_sha256)||
    !p.forecasts.every(row=>object(row)&&['model_checksum','calibration_checksum','input_snapshot_checksum','manifest_sha256'].every(k=>hash(row[k]))))) return false
  const selected=v.selected_candidate
  if(selected===null) return !['OPTIMAL','FEASIBLE'].includes(String(v.status))
  return ['OPTIMAL','FEASIBLE'].includes(String(v.status))&&object(selected)&&typeof selected.candidate_id==='string'&&
    typeof selected.vessel_class==='string'&&request.allowed_candidates.includes(selected.vessel_class)&&selected.currency==='USD'&&
    selected.cargo_quantity_tonnes===request.quantity_tonnes&&selected.cargo_basis===request.weight_basis&&
    number(selected.total_cost)&&breakdown(selected.cost_breakdown)&&
    v.candidate_costs.some(c=>c.candidate_id===selected.candidate_id&&c.cost_breakdown!==null&&c.cost_breakdown.total_amount===selected.total_cost)&&
    !v.rejected_candidates.some(c=>c.candidate_id===selected.candidate_id)&&
    (v.status!=='OPTIMAL'||solver.gap===0)&&
    Math.abs(selected.total_cost-selected.cost_breakdown.total_amount)<0.000001
}
export async function optimize(request: OptimizationInput, signal: AbortSignal) {
  const response=await fetch('/api/v1/dashboard/overview/optimization',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request),signal,cache:'no-store'})
  const body: unknown=await response.json()
  signal.throwIfAborted()
  if(!response.ok) {
    const code=object(body)&&object(body.detail)&&typeof body.detail.code==='string'?body.detail.code:'HTTP_'+response.status
    throw new Error(code+': Research optimization could not complete. Check inputs or retry.')
  }
  if(!validOptimization(body,request))throw new Error('INVALID_RESPONSE: Optimization evidence failed validation.')
  return body
}
