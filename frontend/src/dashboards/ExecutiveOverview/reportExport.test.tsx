
import { afterEach, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { forecastRows, optimizationRows, researchForecastRows, printExecutiveReport } from './reportExport'
import { ForecastSnapshot } from './ForecastSnapshot'
import { ReportActions } from './ReportActions'
import { csv } from './analytics'
import type { ForecastOverviewResponse, ScenarioForecast } from './overviewApi'
import type { OptimizationInput, OptimizationResult } from './optimizationApi'
import type { ResearchForecast, ResearchPayload } from './researchApi'
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.useRealTimers();document.body.innerHTML=''})
const row={route_id:'AUS-HYD-PRD',vessel_class:'Panamax',commodity:'thermal_coal',forecast_origin:'2026-01-01',observation_cutoff:'2025-12-31',target_date:'2026-01-31',horizon_days:30,q10:10,q50:20,q90:30,rate_unit:'USD/DMT'} as ScenarioForecast
const data={provenance:{source:'research_csv',classification:'HISTORICAL_SYNTHETIC_BENCHMARK',mode:'on_demand_historical_inference',read_at_utc:'2026-12-27T00:00:00Z',stale:true,model_version:'model',model_checksum:'a'.repeat(64),calibration_checksum:'b'.repeat(64),input_snapshot_checksum:'c'.repeat(64),warnings:['Research only']},evaluation:{scope_note:'Pooled; not scenario-specific'}} as unknown as ForecastOverviewResponse
it('exports exactly the selected forecast and its units, uncertainty and provenance',()=>{
 const rows=forecastRows(data,row)
 expect(rows).toHaveLength(2)
 expect(rows[1]).toContain('2026-01-31')
 expect(rows[1]).toContain(10)
 expect(rows[1]).toContain(30)
 expect(rows[1]).toContain('a'.repeat(64))
 expect(rows[0].length).toBe(rows[1].length)
})
it('distinguishes archived research and preserves publication timestamp precision',()=>{
 const published={...row,q10:'10',q50:'20',q90:'30',available_at:'2026-12-25T08:38:09.390640Z',generated_at_utc:'2026-12-25T08:30:00Z',eligibility_cutoff:'2026-12-25T18:29:59Z',current_planning_eligible:false,projection_verified:true,model_version:'model',model_checksum:'a'.repeat(64),manifest_sha256:'b'.repeat(64)} as ResearchForecast
 const research={source:'rolling_research',classification:'RESEARCH_ONLY_UNAPPROVED_SIMULATION',decision_cutoff:published.available_at,read_at_utc:'2026-12-27T00:00:00Z',stale:true,warnings:['Archived replay']} as ResearchPayload
 const rows=researchForecastRows(research,published)
 expect(rows[1]).toContain(published.available_at)
 expect(rows[1]).toContain('RESEARCH_ONLY_UNAPPROVED_SIMULATION')
 expect(rows[1]).toContain('false')
 expect(rows[0].length).toBe(rows[1].length)
})
it('preserves null savings, rejection reasons and line-item costs; CSV formulas are neutralized',()=>{
 const result={classification:'RESEARCH_ONLY_UNAPPROVED_SIMULATION',mode:'retrospective_research_replay',status:'INFEASIBLE',selected_candidate:null,oracle_verified:true,
 candidate_costs:[{candidate_id:'candidate',cost_breakdown:null}],
 rejected_candidates:[{candidate_id:'candidate',feasibility:{status:'INFEASIBLE',constraints:[{rejection_reason:'Beam exceeds limit'}]},cost_error:null}],
 solver:{name:'SCIP'},forecast_provenance:{source:'research_csv'},configuration_provenance:{version:'1'},
 savings:{reason:'Scopes differ'},warnings:['=UNSAFE()']} as unknown as OptimizationResult
 const request={quantity_tonnes:10000,weight_basis:'WMT',allowed_candidates:['Panamax']} as OptimizationInput
 const rows=optimizationRows(result,request)
 expect(rows.some(r=>r.includes('Beam exceeds limit'))).toBe(true)
 expect(rows.some(r=>r.includes('Scopes differ')&&r.includes(null))).toBe(true)
 expect(csv(rows)).toContain("'=UNSAFE()")
})
it('disables unavailable exports and uses only the latest rows callback',()=>{
 const rows=vi.fn(()=>[['field'],['current']])
 const {rerender}=render(<ReportActions kind="forecast" disabled rows={rows}/>)
 fireEvent.click(screen.getByRole('button'))
 expect(rows).not.toHaveBeenCalled()
 rerender(<ReportActions kind="forecast" rows={rows}/>)
 const click=vi.spyOn(HTMLAnchorElement.prototype,'click').mockImplementation(()=>{})
 vi.stubGlobal('URL', {createObjectURL:()=> 'blob:test',revokeObjectURL:()=>{}})
 fireEvent.click(screen.getByRole('button'))
 expect(rows).toHaveBeenCalledOnce()
 expect(click).toHaveBeenCalledOnce()
 vi.unstubAllGlobals()
})
it('opens report details for print and restores them after the print session',async()=>{
 vi.useFakeTimers()
 document.body.innerHTML='<div class="eo-page"><details><summary>Data</summary>Value</details></div>'
 const print=vi.spyOn(window,'print').mockImplementation(()=>{})
 printExecutiveReport()
 expect(document.querySelector('details')?.open).toBe(true)
 await act(async()=>vi.advanceTimersByTime(100))
 expect(print).toHaveBeenCalledOnce()
 window.dispatchEvent(new Event('afterprint'))
 expect(document.querySelector('details')?.open).toBe(false)
})

it('disables forecast export for changed draft inputs and while a replacement is loading',()=>{
 const props={state:{status:'ready' as const,data:{...data,forecasts:[row],status:'ready' as const},error:null},
  horizon:30 as const,origin:'2026-01-01',selectedForecast:row,onHorizonChange:vi.fn(),onOriginChange:vi.fn(),
  onSelectForecastId:vi.fn(),onSubmit:vi.fn(),onReset:vi.fn(),onRetry:vi.fn()}
 const {rerender}=render(<ForecastSnapshot {...props}/>)
 expect((screen.getByRole('button',{name:'Export forecast CSV'}) as HTMLButtonElement).disabled).toBe(false)
 rerender(<ForecastSnapshot {...props} exportDisabled/>)
 expect((screen.getByRole('button',{name:'Export forecast CSV'}) as HTMLButtonElement).disabled).toBe(true)
 rerender(<ForecastSnapshot {...props} state={{status:'loading',data:null,error:null}}/>)
 expect((screen.getByRole('button',{name:'Export forecast CSV'}) as HTMLButtonElement).disabled).toBe(true)
})

it('cancels delayed printing when the source view is replaced',async()=>{
 vi.useFakeTimers()
 document.body.innerHTML='<div class="eo-page"><details><summary>Data</summary></details></div>'
 const print=vi.spyOn(window,'print').mockImplementation(()=>{})
 printExecutiveReport()
 document.body.innerHTML='<div class="eo-page">New source loading</div>'
 await act(async()=>vi.advanceTimersByTime(100))
 expect(print).not.toHaveBeenCalled()
})
