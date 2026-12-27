import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ExecutiveOverview from './ExecutiveOverview'

vi.mock('./ResearchChart', () => ({ ResearchChart: ({ trend }: { trend: { date: string; rate: number }[] }) => <div role="img" aria-label={`Historical chart: ${trend.length} points, first mean ${trend[0]?.rate}`} /> }))

const provenance = {
  source: 'research_csv', classification: 'HISTORICAL_SYNTHETIC_BENCHMARK', rate_unit: 'USD/DMT', operational_ready: false,
  read_at_utc: '2026-12-24T12:00:00Z', dataset_revision: 'a'.repeat(64), dataset_observation_count: 4, dataset_series_count: 2,
  coverage_start: '2025-01-01', coverage_end: '2025-02-01', benchmark_matches_documented: false,
  historical_age_days: 691, stale: true, stale_after_days: 30, warnings: ['Synthetic historical benchmark.'],
}
const scenarios = [
  { route_id: 'HLD', origin_port: 'Hay Point', destination_port: 'Haldia', vessel_class: 'Handymax', commodity: 'thermal_coal' },
  { route_id: 'PRD', origin_port: 'Hay Point', destination_port: 'Paradip', vessel_class: 'Panamax', commodity: 'thermal_coal' },
]
function installApi({ failDatabase = false, invalidResponse = false, changedRevision = false } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), 'http://localhost')
    if (failDatabase && url.searchParams.get('source') === 'postgresql') return new Response(JSON.stringify({ detail: { code: 'DATABASE_UNAVAILABLE', message: 'PostgreSQL connection is unavailable. Explicit fallback is required.' } }), { status: 503 })
    if (invalidResponse) return new Response(JSON.stringify({ kpis: { average_freight_rate: 999 } }))
    const empty = url.searchParams.get('start_date') === '2030-01-01'
    const filtered = url.searchParams.has('route_id')
    const source = url.searchParams.get('source') ?? 'postgresql'
    const meta = { ...provenance, source }
    let body: unknown
    if (url.pathname.endsWith('/filters')) {
      body = { provenance: meta, scenarios, routes: scenarios.map(({ route_id, origin_port, destination_port }) => ({ route_id, origin_port, destination_port })), vessel_classes: ['Handymax', 'Panamax'], commodities: ['thermal_coal'] }
    } else if (url.pathname.endsWith('/forecasts')) {
      const horizon = Number(url.searchParams.get('horizon_days') ?? '30')
      body = {
        provenance: { ...meta, mode: 'on_demand_historical_inference', model_version: 'freightiq-capesize-frozen-30-60-v1', model_checksum: 'm'.repeat(64), calibration_checksum: 'c'.repeat(64), input_snapshot_checksum: 'i'.repeat(64) },
        forecast_origin: '2026-01-01', observation_cutoff: '2025-12-31', target_date: horizon === 60 ? '2026-03-02' : '2026-01-31',
        forecasts: empty ? [] : [{ ...scenarios[0], forecast_id: 'fc-1', horizon_days: horizon, forecast_origin: '2026-01-01', observation_cutoff: '2025-12-31', target_date: horizon === 60 ? '2026-03-02' : '2026-01-31', q10: 14.5, q50: 17.25, q90: 25.5, raw_quantile_crossing: false, rate_unit: 'USD/DMT' }],
        evaluation: { status: 'verified', period: '2025_previously_inspected_test', calibration_method: 'vessel_horizon', segment: 'all', segment_value: 'all', horizon_days: horizon, sample_count: 4020, q50_mape_pct: 5.58, empirical_coverage_pct: 90.05, interval_width_usd_dmt: 8.97, mape_definition: 'Q50 MAPE', scope_note: '2025 retrospective synthetic holdout pooled across all 12 scenarios.' },
        status: empty ? 'empty' : 'ready',
      }
    } else if (url.pathname.endsWith('/trends')) {
      body = { provenance: { ...meta, dataset_revision: changedRevision ? 'b'.repeat(64) : meta.dataset_revision }, aggregation: 'arithmetic_mean_of_observations', status: empty ? 'empty' : 'ready', cohorts: empty ? [] : [{ ...scenarios[0], cargo_tonnes: 45000, start: '2025-01-01', end: '2025-02-01', observation_count: filtered ? 2 : 4, average_rate: filtered ? 15 : 25, minimum: 10, maximum: 30, dates_key: 'd'.repeat(64) }], points: empty ? [] : [{ date: '2025-01-01', average_freight_rate: filtered ? 15 : 25, observation_count: filtered ? 2 : 4 }] }
    } else {
      body = { provenance: meta, forecasting_status: 'not_integrated', optimization_status: 'not_integrated', status: empty ? 'empty' : 'ready', selected_scenarios: empty ? [] : filtered ? scenarios.slice(0, 1) : scenarios, kpis: {
        average_freight_rate: empty ? null : filtered ? 15 : 25,
        historical_observation_count: empty ? 0 : filtered ? 2 : 4, distinct_route_count: empty ? 0 : filtered ? 1 : 2,
        supported_series_count: empty ? 0 : filtered ? 1 : 2, vessel_classes: empty ? [] : ['Handymax', 'Panamax'], commodities: empty ? [] : ['thermal_coal'],
        earliest_observation_date: empty ? null : '2025-01-01', latest_observation_date: empty ? null : '2025-02-01',
      } }
    }
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState({}, '', '/') })

describe('Executive Overview historical API interactions', () => {
  it('defaults to PostgreSQL and requires explicit fallback before displaying CSV values', async () => {
    const fetchMock = installApi({ failDatabase: true })
    render(<ExecutiveOverview />)
    expect(await screen.findByRole('heading', { name: 'Historical source unavailable' })).toBeTruthy()
    expect(screen.queryByText('$25.00')).toBeNull()
    expect(fetchMock.mock.calls.every(([url]) => String(url).includes('source=postgresql'))).toBe(true)
    await userEvent.click(screen.getByRole('button', { name: 'Use validated CSV fallback' }))
    expect(await screen.findByText('$25.00')).toBeTruthy()
    expect(screen.getByText('Historical archive · not a live feed')).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Research optimization' })).toBeTruthy()
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('source=research_csv'))).toBe(true)
    expect(screen.queryByText('$170,000')).toBeNull()
  })

  it('submits date and full scenario filters and refreshes KPI and chart together', async () => {
    const fetchMock = installApi()
    render(<ExecutiveOverview />)
    await screen.findByText('$25.00')
    await userEvent.selectOptions(screen.getByLabelText('Route'), 'HLD')
    expect(screen.queryByRole('option', { name: 'Panamax' })).toBeNull()
    await userEvent.selectOptions(screen.getByLabelText('Vessel class'), 'Handymax')
    await userEvent.selectOptions(screen.getByLabelText('Commodity'), 'thermal_coal')
    const from = screen.getByLabelText('From (optional)')
    const to = screen.getByLabelText('To (optional)')
    // Native date edits dispatch change events just as calendar selections do.
    const { fireEvent } = await import('@testing-library/react')
    fireEvent.change(from, { target: { value: '2025-01-01' } })
    fireEvent.change(to, { target: { value: '2025-01-02' } })
    await userEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
    expect(await screen.findByText('$15.00')).toBeTruthy()
    expect(await screen.findByRole('img', { name: 'Historical chart: 1 points, first mean 15' })).toBeTruthy()
    const lastOverview = [...fetchMock.mock.calls].reverse().find(([url]) => String(url).includes('/overview?'))
    const last = new URL(String(lastOverview?.[0]), 'http://localhost')
    expect(Object.fromEntries(last.searchParams)).toMatchObject({ route_id: 'HLD', vessel_class: 'Handymax', commodity: 'thermal_coal', start_date: '2025-01-01', end_date: '2025-01-02' })
    await userEvent.click(within(screen.getByRole('form', { name: 'Dashboard filters' })).getByRole('button', { name: 'Reset' }))
    expect(await screen.findByText('$25.00')).toBeTruthy()
  })

  it('validates reversed dates and renders empty source results without invented metrics', async () => {
    const fetchMock = installApi()
    render(<ExecutiveOverview />)
    await screen.findByText('$25.00')
    const { fireEvent } = await import('@testing-library/react')
    fireEvent.change(screen.getByLabelText('From (optional)'), { target: { value: '2030-01-01' } })
    fireEvent.change(screen.getByLabelText('To (optional)'), { target: { value: '2025-01-01' } })
    expect(screen.getByText('From must be on or before To.')).toBeTruthy()
    expect((screen.getByRole('button', { name: 'Apply filters' }) as HTMLButtonElement).disabled).toBe(true)
    expect(fetchMock.mock.calls.length).toBe(4)
    fireEvent.change(screen.getByLabelText('To (optional)'), { target: { value: '2030-01-31' } })
    await userEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
    expect(await screen.findByRole('heading', { name: 'No observations in this date range' })).toBeTruthy()
    expect(screen.queryByText('$25.00')).toBeNull()
  })

  it('rejects malformed success payloads and mixed revisions', async () => {
    installApi({ invalidResponse: true })
    const view = render(<ExecutiveOverview />)
    expect(await screen.findByText('INVALID_RESPONSE')).toBeTruthy()
    view.unmount()
    installApi({ changedRevision: true })
    render(<ExecutiveOverview />)
    expect(await screen.findByText('SNAPSHOT_CHANGED')).toBeTruthy()
    expect(screen.queryByText('$25.00')).toBeNull()
  })

  it('hides old values during refresh and exposes retry after network failure', async () => {
    const fetchMock = installApi()
    render(<ExecutiveOverview />)
    await screen.findByText('$25.00')
    const rejectors: ((error: Error) => void)[] = []
    fetchMock.mockImplementation(() => new Promise((_resolve, reject) => { rejectors.push(reject) }))
    await userEvent.click(screen.getByRole('button', { name: 'Refresh source' }))
    expect(screen.getByRole('heading', { name: 'Loading validated history' })).toBeTruthy()
    expect(screen.queryByText('$25.00')).toBeNull()
    rejectors.forEach(reject => reject(new Error('network')))
    await waitFor(() => expect(screen.getAllByText('NETWORK_ERROR').length).toBeGreaterThanOrEqual(1))
    expect(screen.getByRole('button', { name: 'Retry source' })).toBeTruthy()
  })

  it('ignores a superseded response after the user changes data source', async () => {
    const fetchMock = installApi()
    const resolveOld: ((response: Response) => void)[] = []
    for (let index = 0; index < 4; index++) {
      fetchMock.mockImplementationOnce(() => new Promise<Response>(resolve => { resolveOld.push(resolve) }))
    }
    render(<ExecutiveOverview />)
    expect(screen.getByRole('heading', { name: 'Loading validated history' })).toBeTruthy()
    await userEvent.selectOptions(screen.getByLabelText('Data source'), 'research_csv')
    await screen.findByText('$25.00')
    await act(async () => { resolveOld.forEach(resolve => resolve(new Response(JSON.stringify({ bad: 'old snapshot' })))) })
    expect(screen.getByText('$25.00')).toBeTruthy()
    expect(screen.queryByText('INVALID_RESPONSE')).toBeNull()
  })

  it.each([
    ['missing cohorts', (body: Record<string, unknown>) => { delete body.cohorts }],
    ['malformed cohorts', (body: Record<string, unknown>) => { body.cohorts = 'not-an-array' }],
    ['invalid cargo_tonnes', (body: Record<string, unknown>) => {
      body.cohorts = [{ ...scenarios[0], cargo_tonnes: -10, start: '2025-01-01', end: '2025-02-01', observation_count: 4, average_rate: 25, minimum: 10, maximum: 30, dates_key: 'd'.repeat(64) }]
    }],
  ])('rejects %s with INVALID_RESPONSE instead of showing an empty comparison table', async (_label, mutate) => {
    const fetchMock = installApi()
    const base = fetchMock.getMockImplementation()!
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const response = await base(input)
      if (String(input).includes('/trends')) {
        const body = await response.json() as Record<string, unknown>
        mutate(body)
        return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
      }
      return response
    })
    render(<ExecutiveOverview />)
    await waitFor(() => expect(screen.getByText('INVALID_RESPONSE')).toBeTruthy())
    expect(screen.queryByText(/No comparable cohorts/)).toBeNull()
  })
})
