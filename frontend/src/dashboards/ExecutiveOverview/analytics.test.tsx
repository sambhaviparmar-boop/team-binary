import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { aggregate, csv, indicators, peers } from './analytics'
import type { Cohort } from './analytics'
import { CohortComparison } from './CohortComparison'
import { TrendAnalytics } from './TrendAnalytics'

vi.mock('./ResearchChart', () => ({
  ResearchChart: ({ trend, period, research }: { trend: unknown[]; period: string; research: boolean }) => (
    <div data-testid="mock-chart" data-period={period} data-count={trend.length} data-research={String(research)} />
  ),
}))

afterEach(cleanup)
const days = [
  {date:'2024-12-31',rate:10,count:2,bdi:100,bpi:60},
  {date:'2025-01-01',rate:40,count:1,bdi:200,bpi:80},
  {date:'2025-01-13',rate:24,count:1},
]
it('weights rates by records and synthetic indices by observed dates across calendar boundaries', () => {
  expect(aggregate(days,'day').map(p => p.rate)).toEqual([10,40,24])
  expect(aggregate(days,'week')[0]).toMatchObject({date:'2024-12-30',count:3,days:2,rate:20,bdi:150,bpi:70})
  expect(aggregate(days,'week')).toHaveLength(2)
  expect(aggregate(days,'month')[1]).toMatchObject({date:'2025-01-01',rate:32,bdi:null})
})
it('uses consecutive daily returns and sample volatility; a missing date breaks the window', () => {
  const rates=[100,110,110,110,110,110,110,110].map((rate,i)=>({date:'2025-01-0'+(i+1), rate,count:1}))
  const result=indicators(rates)
  expect(result.change).toBe(0)
  expect(result.mean).toBe(110)
  expect(result.volatility).toBeCloseTo(10/Math.sqrt(7))
  expect(indicators(days)).toEqual({change:null,mean:null,volatility:null})
})
const row: Cohort={route_id:'A',destination_port:'Paradip',origin_port:'Hay Point',commodity:'coal',vessel_class:'Panamax',cargo_tonnes:50000,start:'2025-01-01',end:'2025-01-02',dates_key:'dates',observation_count:2,average_rate:20,minimum:10,maximum:30}
it('requires matched parcels, dates and fixed dimensions', () => {
  const port={...row,route_id:'B',destination_port:'Visakhapatnam'}
  const vessel={...row,vessel_class:'Capesize'}
  const commodity={...row,commodity:'other'}
  const rows=[row,port,vessel,commodity,{...port,cargo_tonnes:42000},{...port,dates_key:'other'}]
  expect(peers(row,rows,'destination_port')).toEqual([port])
  expect(peers(row,rows,'vessel_class')).toEqual([vessel])
  expect(peers(row,rows,'commodity')).toEqual([commodity])
})
it('selects the actual scenario and explains an empty matched filter',async()=>{
  const select=vi.fn()
  render(<CohortComparison rows={[row]} source="research_csv" onSelect={select}/>)
  await userEvent.click(screen.getByRole('button',{name:/Paradip/}))
  expect(select).toHaveBeenCalledWith(row)
  await userEvent.click(screen.getByLabelText('Matched only'))
  expect(screen.getByRole('status').textContent).toContain('No comparable cohorts')
})
it('quotes CSV text and neutralizes spreadsheet formulas without altering numeric signs',()=>{
  expect(csv([[' =SUM(A1)', 'x,"y"', -1, null]])).toBe('"\' =SUM(A1)","x,""y""","-1",""')
})
it('unknown cargo quantities never match peers', () => {
  const unknown = { ...row, cargo_tonnes: null }
  const peer = { ...row, route_id: 'B', destination_port: 'Visakhapatnam', cargo_tonnes: null }
  expect(peers(unknown, [unknown, peer], 'destination_port')).toEqual([])
})
it('disables trend export on empty datasets and handles aggregation selector', async () => {
  render(<TrendAnalytics days={[]} source="postgresql" scenarios={[]} stale />)
  const exportBtn = screen.getByRole('button', { name: 'Export trend CSV' })
  expect(exportBtn.hasAttribute('disabled')).toBe(true)
  expect(exportBtn.getAttribute('type')).toBe('button')
  await userEvent.selectOptions(screen.getByLabelText('Aggregation'), 'week')
  expect(screen.getByTestId('mock-chart').getAttribute('data-period')).toBe('week')
})
it('shows single-scenario indicators only for one scenario and hides BDI/BPI in research mode', async () => {
  const sc = { route_id: 'A', origin_port: 'Hay Point', destination_port: 'Paradip', vessel_class: 'Panamax', commodity: 'thermal_coal' }
  const { rerender } = render(<TrendAnalytics days={days} source="postgresql" scenarios={[sc]} stale={false} />)
  expect(screen.getByText(/Latest scenario indicators/)).toBeTruthy()
  rerender(<TrendAnalytics days={days} source="rolling_research" scenarios={[sc, { ...sc, route_id: 'B' }]} stale />)
  expect(screen.queryByText(/Latest scenario indicators/)).toBeNull()
  expect(screen.getByText(/Select one route, vessel and commodity/)).toBeTruthy()
  await userEvent.click(screen.getByText('View accessible data'))
  expect(screen.queryByText('BDI proxy')).toBeNull()
  expect(screen.queryByText('BPI proxy')).toBeNull()
})
