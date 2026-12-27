
import { StrictMode } from 'react'
import { afterEach, expect, it } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import { EvidenceSession, CompletionActivity, SessionActivity, EvidenceSummary, OptimizationExplanation, evidenceAlerts } from './EvidenceSummary'
import type { OptimizationResult } from './optimizationApi'
afterEach(cleanup)
it('derives severity from freshness, integrity, publication and scheduler evidence and deduplicates warnings',()=>{
 const alerts=evidenceAlerts({source:'rolling_research',status:'unavailable',stale:true,integrity:'failed',
  publication:'archived',schedulers:[{name:'publisher',status:'not_running'}],warnings:['Research only','Research only']})
 expect(alerts.filter(a=>a.message==='Research only')).toHaveLength(1)
 expect(alerts.some(a=>a.severity==='Error'&&a.message.includes('integrity'))).toBe(true)
 expect(alerts.some(a=>a.severity==='Warning'&&a.message.includes('archived publications'))).toBe(true)
 expect(alerts.some(a=>a.message.includes('not_running'))).toBe(true)
 expect(alerts.every(a=>!a.message.includes('market movement'))).toBe(true)
})
it('labels historical evidence separately from archived research',()=>{
 render(<EvidenceSummary source="research_csv" status="ready" stale warnings={['CSV explicitly selected']}/>)
 expect(screen.getByText(/Historical synthetic benchmark archive/)).toBeTruthy()
 expect(screen.getByText('CSV explicitly selected')).toBeTruthy()
})
it('records successful completion once across rerenders and StrictMode effects',async()=>{
 const response={}
 function View({ready}:{ready:boolean}){
  return <><CompletionActivity response={response} ready={ready} source="postgresql" action="Historical source read" status="Completed; validated" evidenceAt="2026-01-01T00:00:00Z"/><SessionActivity/></>
 }
 const {rerender}=render(<StrictMode><EvidenceSession><View ready={false}/></EvidenceSession></StrictMode>)
 expect(screen.queryByText('Historical source read')).toBeNull()
 rerender(<StrictMode><EvidenceSession><View ready/></EvidenceSession></StrictMode>)
 await waitFor(()=>expect(screen.getAllByText('Historical source read')).toHaveLength(1))
 rerender(<StrictMode><EvidenceSession><View ready/></EvidenceSession></StrictMode>)
 expect(screen.getAllByText('Historical source read')).toHaveLength(1)
 expect(screen.getByText(/Browser completion:/)).toBeTruthy()
 expect(screen.getByText(/Source evidence time:/)).toBeTruthy()
})
it('ignores stale or canceled responses and retains real previous session activity',async()=>{
 const old={},fresh={}
 function View({response,ready}:{response:object;ready:boolean}){
  return <><CompletionActivity response={response} ready={ready} source="research_csv" action="Forecast completed" status="Completed"/><SessionActivity/></>
 }
 const {rerender}=render(<EvidenceSession><View response={old} ready={false}/></EvidenceSession>)
 expect(screen.queryByText('Forecast completed')).toBeNull()
 rerender(<EvidenceSession><View response={fresh} ready/></EvidenceSession>)
 await screen.findByText('Forecast completed')
 rerender(<EvidenceSession><View response={old} ready={false}/></EvidenceSession>)
 expect(screen.getAllByText('Forecast completed')).toHaveLength(1)
})
it('explains only verified costed selections and uses supplied rejection reasons',()=>{
 const result={status:'OPTIMAL',oracle_verified:true,selected_candidate:{candidate_id:'p',vessel_class:'Panamax',total_cost:100,
  cost_breakdown:{lines:[{cost_code:'freight',included_in_freight:false}]}},
  candidate_costs:[{candidate_id:'p',cost_breakdown:{total_amount:100}}],
  rejected_candidates:[{candidate_id:'c',vessel_class:'Capesize',feasibility:{status:'INFEASIBLE',constraints:[{rejection_reason:'Beam exceeds berth limit'}]},cost_error:null}],
  savings:{reason:'Scopes differ'}} as unknown as OptimizationResult
 const {rerender}=render(<OptimizationExplanation result={result}/>)
 expect(screen.getByText(/minimum complete cost/)).toBeTruthy()
 expect(screen.getByText(/Beam exceeds berth limit/)).toBeTruthy()
 expect(screen.getByText(/Scopes differ/)).toBeTruthy()
 expect(screen.getByText(/operational_ready=false/)).toBeTruthy()
 rerender(<OptimizationExplanation result={{...result,oracle_verified:false} as unknown as OptimizationResult}/>)
 expect(screen.queryByText(/minimum complete cost/)).toBeNull()
 expect(screen.getByText(/No verified feasible selection/)).toBeTruthy()
})

it('bounds temporary activity to 20 real distinct completions',async()=>{
 const responses=Array.from({length:21},()=>({}))
 render(<EvidenceSession>{responses.map((response,i)=><CompletionActivity key={i} response={response} ready source="research_csv" action={'Request '+i} status="Completed"/>)}<SessionActivity/></EvidenceSession>)
 await screen.findByText('Request 20')
 expect(screen.queryByText('Request 0')).toBeNull()
 expect(screen.getAllByText(/^Request \d+$/)).toHaveLength(20)
})
