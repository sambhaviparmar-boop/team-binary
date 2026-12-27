import { useEffect, useRef, useState } from 'react'
import { optimize } from './optimizationApi'
import type { OptimizationInput, OptimizationResult } from './optimizationApi'
export function useOptimization() {
  const active=useRef<AbortController|null>(null)
  const generation=useRef(0)
  const [state,setState]=useState<{loading:boolean;data:OptimizationResult|null;error:string|null}>({loading:false,data:null,error:null})
  function clear() {
    generation.current++
    active.current?.abort()
    active.current=null
    setState({loading:false,data:null,error:null})
  }
  useEffect(()=>()=>{generation.current++;active.current?.abort()},[])
  async function run(request:OptimizationInput) {
    clear()
    const token=generation.current
    const controller=new AbortController()
    active.current=controller
    setState({loading:true,data:null,error:null})
    const timer=window.setTimeout(()=>{
      controller.abort()
      if(token===generation.current)setState({loading:false,data:null,error:'TIMEOUT: Request deadline exceeded. Retry the research source.'})
    },180000)
    try {
      const data=await optimize(request,controller.signal)
      if(token===generation.current&&!controller.signal.aborted)setState({loading:false,data,error:null})
    }catch(e){
      if(token===generation.current&&!controller.signal.aborted)setState({loading:false,data:null,error:e instanceof Error?e.message:'Research request failed.'})
    }finally{window.clearTimeout(timer)}
  }
  return {...state,run,clear}
}
