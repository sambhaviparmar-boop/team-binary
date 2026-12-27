// Synthetic HTTP contract fixtures for UI tests only; no production publications.
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ExecutiveOverview from './ExecutiveOverview'
import { isResearchPayload } from './researchApi'

vi.mock('./ResearchChart', () => ({ ResearchChart: ({ trend }: { trend: unknown[] }) => <div role="img" aria-label={`Research chart with ${trend.length} points`} /> }))

const scenario = { route_id: 'TEST-PRD', vessel_class: 'Capesize', commodity: 'thermal_coal', origin_port: 'Test origin', destination_port: 'Test destination' }
const fixture = {
  source: 'rolling_research', classification: 'RESEARCH_ONLY_UNAPPROVED_SIMULATION', operational_ready: false, rate_unit: 'USD/DMT',
  status: 'ready', integrity: 'verified', read_at_utc: '2026-12-25T05:00:00Z', decision_cutoff: '2026-12-25T05:00:00Z', revision: 'test-only', manifest_sha256: 'a'.repeat(64),
  stale: true, latest_observation_date: '2026-12-12', latest_freight_rate: 17.5,
  coverage: { start: '2026-12-11', end: '2026-12-12', observation_count: 2, selected_observation_count: 2, supported_series_count: 1, route_count: 1 },
  scenarios: [scenario], selected_scenarios: [scenario], trend: [{ date: '2026-12-12', average_rate: 17.5, observation_count: 1 }], forecast_status: 'archived',
  forecasts: [{ ...scenario, forecast_id: 'TEST-FORECAST', forecast_origin: '2026-12-13', observation_cutoff: '2026-12-12', target_date: '2027-01-12', horizon_days: 30,
    q10: '10', q50: '18', q90: '25', available_at: '2026-12-12T19:00:00Z', generated_at_utc: '2026-12-12T18:59:00Z', eligibility_cutoff: '2026-12-13T18:29:59Z',
    current_planning_eligible: false, model_version: 'test-fixture-model', model_checksum: 'b'.repeat(64), manifest_sha256: 'c'.repeat(64), projection_verified: true }],
  warnings: ['Synthetic test fixture; not a production publication.'],
  pipeline: { checked_at: '2026-12-25T05:00:00Z', state: 'STALE', database_connectivity: 'available', last_successful_synchronization: '2026-12-12T19:05:00Z',
    latest_synchronized_observation_date: '2026-12-12', latest_publication_origin: '2026-12-13', latest_publication_available_at: '2026-12-12T19:00:00Z',
    latest_successful_publication_run: '2026-12-12T19:00:00Z', missed_publication_days: 12,
    schedulers: [{ name: 'publisher', configured_local_time: '00:15', timezone: 'Asia/Kolkata', status: 'not_running', checked_at: '2026-12-25T05:00:00Z', next_execution: null }] },
}
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState({}, '', '/') })

function start(body: unknown = fixture) {
  window.history.replaceState({}, '', '/?source=rolling_research')
  const mock = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response(JSON.stringify(body), { status: 200 }))
  vi.stubGlobal('fetch', mock)
  render(<ExecutiveOverview />)
  return mock
}

describe('Explicit rolling research source', () => {
  it.runIf(process.env.FREIGHTIQ_FRONTEND_LIVE_TEST === '1')('renders the actual local authenticated API response through the production client', async () => {
    // Capture before mounting: avoid expensive DOM polling while the original
    // reader validates the complete private ledger on a memory-limited host.
    const response = await globalThis.fetch('http://127.0.0.1:5173/api/v1/dashboard/overview/research', { signal: AbortSignal.timeout(60000) })
    expect(response.status).toBe(200)
    const received: unknown = await response.json()
    expect(isResearchPayload(received)).toBe(true)
    if (!isResearchPayload(received) || received.status !== 'ready' || received.latest_freight_rate === null) throw new Error('Live authenticated research is unavailable')
    window.history.replaceState({}, '', '/?source=rolling_research')
    vi.stubGlobal('fetch', async () => new Response(JSON.stringify(received)))
    render(<ExecutiveOverview />)
    expect(received.integrity).toBe('verified')
    expect(await screen.findByText(`$${received.latest_freight_rate.toFixed(2)}`)).toBeTruthy()
    expect(screen.getAllByText('Synthetic Research Data — Not Approved for Operational Use').length).toBeGreaterThan(0)
    expect(await screen.findByRole('img', { name: `Research chart with ${received.trend.length} points` })).toBeTruthy()
    expect(received.forecasts.length).toBeGreaterThan(0)
    expect(screen.getByText(`$${Number(received.forecasts[0].q50).toFixed(2)}`)).toBeTruthy()
  }, 90000)
  it('switches from pending historical requests to research and ignores their late responses', async () => {
    const oldResponses: ((response: Response) => void)[] = []
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).includes('/overview/research?')) return new Response(JSON.stringify(fixture))
      return new Promise<Response>(resolve => oldResponses.push(resolve))
    }))
    render(<ExecutiveOverview />)
    expect(screen.getByRole('heading', { name: 'Loading validated history' })).toBeTruthy()
    await userEvent.selectOptions(screen.getByLabelText('Data source'), 'rolling_research')
    await screen.findByText('$17.50')
    await act(async () => oldResponses.forEach(resolve => resolve(new Response(JSON.stringify({ stale: 'old historical response' })))))
    expect(screen.getByText('$17.50')).toBeTruthy()
    expect(screen.queryByRole('heading', { name: 'Historical source unavailable' })).toBeNull()
  })
  it('renders authenticated contract values with stale/archive warnings and no operational claim', async () => {
    const mock = start()
    expect(await screen.findByText('$17.50')).toBeTruthy()
    expect(screen.getByText('Synthetic Research Data — Not Approved for Operational Use')).toBeTruthy()
    expect(screen.getByText('Archived snapshot — not current planning guidance')).toBeTruthy()
    expect(screen.getByText('$18.00')).toBeTruthy()
    expect(screen.getByText(/publisher: not running/)).toBeTruthy()
    expect(screen.getByText(/Next verified execution: Not Available/)).toBeTruthy()
    expect(await screen.findByRole('img', { name: 'Research chart with 1 points' })).toBeTruthy()
    expect(mock.mock.calls.length).toBe(1)
  })

  it('switches to an explicit historical source and removes all research values while loading', async () => {
    const mock = start()
    await screen.findByText('$17.50')
    mock.mockImplementation(() => new Promise<Response>(() => {}))
    await userEvent.selectOptions(screen.getByLabelText('Data source'), 'research_csv')
    expect(screen.queryByText('$17.50')).toBeNull()
    expect(screen.queryByText('$18.00')).toBeNull()
    expect(screen.getByRole('heading', { name: 'Loading validated history' })).toBeTruthy()
    expect(mock.mock.calls.slice(1).every(call => String(call[0]).includes('source=research_csv'))).toBe(true)
  })

  it('submits an exact scenario and UTC cutoff and hides old values during refresh', async () => {
    const mock = start()
    await screen.findByText('$17.50')
    await userEvent.selectOptions(screen.getByLabelText('Route'), scenario.route_id)
    await userEvent.selectOptions(screen.getByLabelText('Vessel class'), scenario.vessel_class)
    await userEvent.selectOptions(screen.getByLabelText('Commodity'), scenario.commodity)
    fireEvent.change(screen.getByLabelText('Decision cutoff (UTC)'), { target: { value: '2026-12-13T01:00' } })
    mock.mockImplementation(() => new Promise<Response>(() => {}))
    await userEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
    expect(screen.queryByText('$17.50')).toBeNull()
    expect(screen.getByRole('heading', { name: 'Loading authenticated research' })).toBeTruthy()
    const url = new URL(String(mock.mock.calls.at(-1)?.[0]), 'http://localhost')
    expect(Object.fromEntries(url.searchParams)).toMatchObject({ route_id: scenario.route_id, vessel_class: scenario.vessel_class, commodity: scenario.commodity, decision_cutoff: '2026-12-13T01:00:00.000Z' })
  })

  it('handles unavailable and empty evidence without inventing forecasts', async () => {
    const unavailable = { ...fixture, status: 'unavailable', integrity: 'unavailable', latest_freight_rate: null, latest_observation_date: null, forecasts: [], trend: [], forecast_status: 'unavailable' }
    start(unavailable)
    expect(await screen.findByRole('heading', { name: 'Research source unavailable' })).toBeTruthy()
    expect(screen.queryByText('$17.50')).toBeNull()
    expect(screen.queryByText('$18.00')).toBeNull()
    cleanup()
    start({ ...unavailable, status: 'empty', integrity: 'verified' })
    expect(await screen.findByRole('heading', { name: 'No eligible research observations' })).toBeTruthy()
  })

  it('rejects malformed provenance, nonfinite/crossed quantiles and publications after their eligibility cutoff', () => {
    expect(isResearchPayload(fixture)).toBe(true)
    expect(isResearchPayload({ ...fixture, classification: 'REAL_MARKET' })).toBe(false)
    expect(isResearchPayload({ ...fixture, latest_observation_date: '2099-01-01' })).toBe(false)
    for (const patch of [{ q50: 'NaN' }, { q10: '99' }, { available_at: '2026-12-15T00:00:00Z' }]) {
      expect(isResearchPayload({ ...fixture, forecasts: [{ ...fixture.forecasts[0], ...patch }] })).toBe(false)
    }
  })

  it('ignores superseded research responses and exposes network retry', async () => {
    const mock = start()
    await screen.findByText('$17.50')
    let reject: (error: Error) => void = () => {}
    mock.mockImplementation(() => new Promise<Response>((_resolve, rejectPromise) => { reject = rejectPromise }))
    await userEvent.click(screen.getByRole('button', { name: 'Refresh source' }))
    await act(async () => reject(new Error('Research network unavailable')))
    expect(await screen.findByRole('heading', { name: 'Research request failed' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Retry source' })).toBeTruthy()
    expect(screen.queryByText('$17.50')).toBeNull()
    await waitFor(() => expect(screen.getByText('Research network unavailable')).toBeTruthy())
  })
})
