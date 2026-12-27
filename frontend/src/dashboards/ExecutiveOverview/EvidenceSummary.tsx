import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { OverviewSource } from './researchApi'
import type { OptimizationResult } from './optimizationApi'

interface Activity { id:number; action:string; source:OverviewSource; status:string; completedAt:string; evidenceAt?:string; evidenceLabel?:string }
interface Completion { action:string; source:OverviewSource; status:string; evidenceAt?:string; evidenceLabel?:string }
const SessionContext=createContext<{items:Activity[];record:(response:object,completion:Completion)=>void}>({items:[],record:()=>{}})

export function EvidenceSession({children}:{children:ReactNode}) {
  const [items,setItems]=useState<Activity[]>([])
  const seen=useRef(new WeakMap<object,Set<string>>())
  const nextId=useRef(0)
  const record=useCallback((response:object,completion:Completion)=>{
    const key=completion.source+'|'+completion.action
    const keys=seen.current.get(response)??new Set<string>()
    if(keys.has(key))return
    keys.add(key);seen.current.set(response,keys)
    const entry={...completion,id:++nextId.current,completedAt:new Date().toISOString()}
    setItems(previous=>[entry,...previous].slice(0,20))
  },[])
  return <SessionContext.Provider value={{items,record}}>{children}</SessionContext.Provider>
}
export function CompletionActivity({response,ready,...completion}:{response:object|null|undefined;ready:boolean}&Completion) {
  const {record}=useContext(SessionContext)
  const {action,source,status,evidenceAt,evidenceLabel}=completion
  useEffect(()=>{if(ready&&response)record(response,{action,source,status,evidenceAt,evidenceLabel})},[response,ready,record,action,source,status,evidenceAt,evidenceLabel])
  return null
}
export function SessionActivity() {
  const {items}=useContext(SessionContext)
  return <section className="eo-panel"><header className="eo-panel-head"><div><h2>Recent activity</h2><p>Temporary session activity · latest 20 completed requests · clears when this dashboard is left or reloaded</p></div></header>
    {items.length?<ol className="eo-activity">{items.map(item=><li key={item.id}><span className="eo-activity-dot" aria-hidden="true"/><div>
      <strong>{item.action}</strong><p>{item.source} · {item.status}</p><time dateTime={item.completedAt}>Browser completion: {item.completedAt}</time>
      {item.evidenceAt&&<p>{item.evidenceLabel??'Source evidence time'}: {item.evidenceAt}</p>}
    </div></li>)}</ol>:<p role="status">No successfully completed requests recorded in this dashboard session.</p>}
  </section>
}
interface EvidenceProps {
 source:OverviewSource;status:string;stale?:boolean;warnings:string[];integrity?:string;publication?:string
 schedulers?:{name:string;status:string}[]
}
export function evidenceAlerts({source,status,stale,warnings,integrity,publication,schedulers=[]}:EvidenceProps) {
 const alerts:{severity:'Information'|'Warning'|'Error';message:string}[]=[]
 alerts.push({severity:'Information',message:source==='rolling_research'?'Authenticated synthetic research archive; retrospective replay only.':'Historical synthetic benchmark archive; not a live market feed.'})
 if(status==='error'||status==='unavailable')alerts.push({severity:'Error',message:'The selected source is unavailable. No substitute source is implied.'})
 if(integrity==='failed')alerts.push({severity:'Error',message:'Research integrity verification failed.'})
 else if(integrity&&integrity!=='verified')alerts.push({severity:'Warning',message:'Research integrity could not be verified.'})
 if(stale)alerts.push({severity:'Warning',message:'The selected archive is stale for its stated cutoff. Check observation and publication dates.'})
 if(publication==='archived')alerts.push({severity:'Warning',message:'Displayed forecasts are archived publications, unavailable for current-day planning.'})
 else if(publication==='unavailable')alerts.push({severity:'Warning',message:'No eligible verified publication is available at the selected cutoff.'})
 for(const scheduler of schedulers)if(scheduler.status!=='running')alerts.push({severity:'Warning',message:scheduler.name+' scheduler: '+scheduler.status+'. No execution was triggered.'})
 for(const message of warnings)alerts.push({severity:'Information',message})
 return alerts.filter((a,i,all)=>all.findIndex(b=>b.message===a.message)===i)
}
export function EvidenceSummary(props:EvidenceProps) {
 const alerts=evidenceAlerts(props)
 return <section className="eo-panel"><header className="eo-panel-head"><div><h2>Alerts & evidence</h2><p>Current response evidence · no persisted alert history</p></div></header>
 <ul className="eo-alert-list" aria-live="polite">{alerts.map(a=><li key={a.message}><span className={'eo-evidence-severity '+a.severity.toLowerCase()}>{a.severity}</span><p>{a.message}</p></li>)}</ul></section>
}
export function rejectionReasons(value:unknown) {
 if(!value||typeof value!=='object')return []
 const constraints=(value as Record<string,unknown>).constraints
 return Array.isArray(constraints)?constraints.flatMap(c=>c&&typeof c==='object'&&typeof c.rejection_reason==='string'?[c.rejection_reason]:[]):[]
}
export function OptimizationExplanation({result}:{result:OptimizationResult}) {
 const selected=result.selected_candidate
 const selectedReject=result.rejected_candidates.some(r=>r.candidate_id===selected?.candidate_id)
 const costed=selected&&result.candidate_costs.some(c=>c.candidate_id===selected.candidate_id&&c.cost_breakdown?.total_amount===selected.total_cost)
 const verified=result.oracle_verified===true&&!!selected&&!selectedReject&&costed&&['OPTIMAL','FEASIBLE'].includes(result.status)
 return <aside className="eo-optimization-explanation" aria-label="Research selection explanation">
 <h4>Research selection explanation</h4>
 {verified&&selected?<p>{selected.vessel_class} passed the returned candidate feasibility checks and independent oracle verification.
 {result.status==='OPTIMAL'?' It has the minimum complete cost among the admitted feasible candidates.':' This is a feasible result; global optimality is not asserted.'}
 {' '}The cost includes {selected.cost_breakdown.lines.filter(l=>!l.included_in_freight).map(l=>l.cost_code).join(', ')} in USD.</p>:<p>No verified feasible selection can be explained for this result.</p>}
 {result.rejected_candidates.map(r=><p key={r.candidate_id}>{r.vessel_class} rejected: {[...rejectionReasons(r.feasibility),...(r.cost_error?[r.cost_error]:[])].join(' | ')||r.feasibility.status}</p>)}
 <p>Baseline limitation: {result.savings.reason}</p><p>RESEARCH_ONLY_UNAPPROVED_SIMULATION · operational_ready=false. Synthetic scenario comparison; no operational advice.</p>
 </aside>
}
