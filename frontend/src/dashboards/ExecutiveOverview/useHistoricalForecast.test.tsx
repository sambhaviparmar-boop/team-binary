
import { afterEach, expect, it, vi } from 'vitest'
import { act, cleanup, renderHook, waitFor } from '@testing-library/react'
import { useHistoricalForecast } from './useHistoricalForecast'
import { loadHistoricalForecast } from './overviewApi'
vi.mock('./overviewApi',async original=>({...await original<typeof import('./overviewApi')>(),loadHistoricalForecast:vi.fn()}))
afterEach(()=>{cleanup();vi.useRealTimers();vi.resetAllMocks()})
const params={source:'research_csv' as const,horizon:30 as const,origin:'',route:'all',vessel:'all',commodity:'all'}
it('aborts superseded requests and ignores their late completion',async()=>{
 let finish:(value:never)=>void=()=>{}
 const signals:AbortSignal[]=[]
 vi.mocked(loadHistoricalForecast).mockImplementationOnce((_p,signal)=>{signals.push(signal);return new Promise(resolve=>{finish=resolve})})
 .mockRejectedValueOnce(new Error('current failure'))
 const {result,rerender}=renderHook(({source})=>useHistoricalForecast({...params,source},0,true),{initialProps:{source:'research_csv' as 'research_csv'|'postgresql'}})
 rerender({source:'postgresql'})
 expect(signals[0].aborted).toBe(true)
 await waitFor(()=>expect(result.current.status).toBe('error'))
 await act(async()=>finish({status:'ready'} as never))
 expect(result.current.status).toBe('error')
})
it('times out even if transport ignores abort and rejects late success',async()=>{
 vi.useFakeTimers()
 let finish:(value:never)=>void=()=>{}
 vi.mocked(loadHistoricalForecast).mockImplementation(()=>new Promise(resolve=>{finish=resolve}))
 const {result}=renderHook(()=>useHistoricalForecast(params,0,true))
 await act(async()=>vi.advanceTimersByTime(60000))
 expect(result.current.error?.code).toBe('TIMEOUT')
 await act(async()=>finish({status:'ready'} as never))
 expect(result.current.error?.code).toBe('TIMEOUT')
})
