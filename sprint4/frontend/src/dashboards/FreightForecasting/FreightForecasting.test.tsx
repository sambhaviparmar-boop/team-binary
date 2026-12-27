import React from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '../../AppRoutes'
import { ForecastControls } from './ForecastControls'
import { ForecastSummary } from './ForecastSummary'
import { FreightTrendChart } from './FreightTrendChart'
import { ModelPerformance } from './ModelPerformance'
import { INITIAL_SELECTION, SUPPORTED_HORIZONS, SUPPORTED_SCENARIOS, validateForecastSelection } from './forecast-reference'
import type { ForecastCapabilities, ForecastResult, ForecastSelection } from '../../types/forecast-types'

const capabilities: ForecastCapabilities = {
  forecastServiceAvailable: true,
  supportedScenarios: SUPPORTED_SCENARIOS,
  supportedHorizons: [30, 60],
  earliestObservationDate: '2021-01-01',
  latestObservationDate: '2025-12-31',
  modelIdentifier: 'FreightIQ frozen Capesize-inclusive quantile LightGBM',
  modelSha256: 'a'.repeat(64),
  calibrationSha256: 'b'.repeat(64),
  featureContractSha256: 'c'.repeat(64),
  dataSourceClassification: 'synthetic',
  observationSource: 'checksummed research CSV freight observations',
}

const forecast: ForecastResult = {
  ...INITIAL_SELECTION,
  requestId: 'test-request',
  idempotencyKey: 'test-idempotency-key',
  persistenceStatus: 'saved',
  persistenceError: null,
  targetDate: '2026-01-30',
  q10: 17.25,
  q50: 18.7,
  q90: 28.1,
  q10Raw: 17.3,
  q50Raw: 18.7,
  q90Raw: 29.1,
  rateUnit: 'USD/DMT',
  currency: 'USD',
  modelVersion: capabilities.modelIdentifier,
  modelSha256: capabilities.modelSha256,
  calibrationProvenance: 'quantile_models_capesize.interval_calibration.json',
  calibrationSha256: capabilities.calibrationSha256,
  featureContractSha256: capabilities.featureContractSha256,
  observationSource: capabilities.observationSource,
  generatedAt: '2026-12-25T00:00:00Z',
  dataClassification: 'synthetic',
  validationStatus: 'valid',
  latestObservationDate: '2025-12-31',
}

function response(body: unknown, ok = true) {
  return { ok, status: ok ? 200 : 422, json: async () => body }
}

function mockFetch(forecastResponse: unknown = {
  request_id: forecast.requestId,
  route_id: forecast.routeId,
  vessel_class: forecast.vesselClass,
  commodity: forecast.commodity,
  as_of_date: forecast.originDate,
  target_date: forecast.targetDate,
  horizon_days: forecast.horizonDays,
  q10_raw: forecast.q10Raw,
  q50_raw: forecast.q50Raw,
  q90_raw: forecast.q90Raw,
  q10_calibrated: forecast.q10,
  q50: forecast.q50,
  q90_calibrated: forecast.q90,
  prediction_interval_width: forecast.q90 - forecast.q10,
  rate_unit: forecast.rateUnit,
  currency: forecast.currency,
  model_identifier: forecast.modelVersion,
  model_sha256: forecast.modelSha256,
  calibration_provenance: forecast.calibrationProvenance,
  calibration_sha256: forecast.calibrationSha256,
  feature_contract_sha256: forecast.featureContractSha256,
  observation_source: forecast.observationSource,
  latest_observation_date: forecast.latestObservationDate,
  data_classification: forecast.dataClassification,
  validation_status: forecast.validationStatus,
  generated_at: forecast.generatedAt,
}) {
  const savedForecasts: Record<string, unknown>[] = []
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.includes('/api/v1/forecasts/runs?')) {
      const query = new URL(url, 'http://local').searchParams
      const matching = savedForecasts.filter((item) => (!query.get('route_id') || item.route_id === query.get('route_id'))
        && (!query.get('horizon_days') || String(item.horizon_days) === query.get('horizon_days'))
        && (!query.get('vessel_class') || item.vessel_class === query.get('vessel_class'))
        && (!query.get('commodity') || item.commodity === query.get('commodity')))
      const offset = Number(query.get('offset') ?? 0)
      const limit = Number(query.get('limit') ?? 20)
      return response({ items: matching.slice(offset, offset + limit), total: matching.length, limit, offset })
    }
    if (url.includes('/api/v1/forecasts/runs/')) return response({}, false)
    if (url.includes('/api/v1/forecasts/history?')) {
      const query = new URL(url, 'http://local').searchParams
      return response({
        route_id: query.get('route_id'), vessel_class: query.get('vessel_class'), commodity: query.get('commodity'),
        requested_start_date: query.get('start_date'), requested_end_date: query.get('end_date'),
        available_start_date: '2021-01-01', available_end_date: '2025-12-31', observation_count: 3,
        observations: [
          { assessment_date: '2025-12-29', freight_rate: 42.1, currency: 'USD', rate_unit: 'USD/DMT', source_identity: 'synthetic-source', data_classification: 'synthetic' },
          { assessment_date: '2025-12-30', freight_rate: 43.2, currency: 'USD', rate_unit: 'USD/DMT', source_identity: 'synthetic-source', data_classification: 'synthetic' },
          { assessment_date: '2025-12-31', freight_rate: 44.2, currency: 'USD', rate_unit: 'USD/DMT', source_identity: 'synthetic-source', data_classification: 'synthetic' },
        ],
        assessment_date: '2025-12-31', currency: 'USD', rate_unit: 'USD/DMT', source: query.get('source'),
        source_identity: ['synthetic-source'], data_classification: 'synthetic',
        index_classification: 'synthetic_proxy_not_historical_observation', latest_available_observation_date: '2025-12-31',
        assessed_at: '2026-12-25T00:00:00Z', freshness: 'historical_snapshot',
      })
    }
    if (url.endsWith('/api/v1/health')) return response({ status: 'ok', service: 'freightiq-api', version: '0.1.0' })
    if (url.includes('/api/v1/forecasts/metrics?')) {
      const segment = new URL(url).searchParams.get('segment') ?? 'all'
      return response({ model_identifier: 'two_horizon_frozen', model_segment: segment, evaluation_split: 'synthetic 2025 test split', evaluation_start_date: '2025-01-01', evaluation_end_date: '2025-12-31', source_artifact: 'FreightForcasting/data/processed/capesize_h1_h60/models/test_metrics.csv', data_classification: 'synthetic', rate_unit: 'USD/DMT', metrics: [30, 60].map((horizon) => ({ horizon_days: horizon, rows: horizon === 30 ? 4020 : 3660, q10_pinball: 0.25, q50_pinball: 0.57, q90_pinball: 0.71, q50_mae: 1.14, q50_rmse: 1.58, q50_mape: 5.58, interval_coverage: 90, interval_width: 8.97 })) })
    }
    if (url.endsWith('/api/v1/forecasts/capabilities')) return response({
      forecast_service_available: true,
      supported_scenarios: capabilities.supportedScenarios.map((scenario) => ({ route_id: scenario.routeId, vessel_class: scenario.vesselClass, commodity: scenario.commodity })),
      supported_horizons: capabilities.supportedHorizons,
      earliest_observation_date: capabilities.earliestObservationDate,
      latest_observation_date: capabilities.latestObservationDate,
      model_identifier: capabilities.modelIdentifier,
      model_sha256: capabilities.modelSha256,
      calibration_sha256: capabilities.calibrationSha256,
      feature_contract_sha256: capabilities.featureContractSha256,
      data_source_classification: capabilities.dataSourceClassification,
      observation_source: capabilities.observationSource,
    })
    if (init?.method === 'POST' && url.endsWith('/api/v1/forecasts')) {
      const idempotencyKey = new Headers(init.headers).get('Idempotency-Key') ?? 'generated-test-key'
      const persist = (body: unknown) => {
        const saved = { ...(body as Record<string, unknown>), idempotency_key: idempotencyKey, persistence_status: 'saved', persistence_error: null }
        savedForecasts.unshift(saved)
        return response(saved)
      }
      const request = JSON.parse(String(init.body)) as { horizon_days: number; route_id: string; vessel_class: string; commodity: string; as_of_date: string }
      if (request.horizon_days !== forecast.horizonDays) {
        const target = new Date(`${request.as_of_date}T00:00:00Z`)
        target.setUTCDate(target.getUTCDate() + request.horizon_days)
        const targetDate = target.toISOString().slice(0, 10)
        return persist({
          request_id: `test-${request.horizon_days}`, route_id: request.route_id, vessel_class: request.vessel_class, commodity: request.commodity,
          as_of_date: request.as_of_date, target_date: targetDate, horizon_days: request.horizon_days,
          q10_raw: 17, q50_raw: 19, q90_raw: 28, q10_calibrated: 17, q50: request.horizon_days === 60 ? 19.5 : 18.7, q90_calibrated: 28.1,
          prediction_interval_width: 11.1, rate_unit: 'USD/DMT', currency: 'USD', model_identifier: capabilities.modelIdentifier,
          model_sha256: capabilities.modelSha256, calibration_provenance: 'quantile_models_capesize.interval_calibration.json',
          calibration_sha256: capabilities.calibrationSha256, feature_contract_sha256: capabilities.featureContractSha256,
          observation_source: capabilities.observationSource, latest_observation_date: '2025-12-31', data_classification: 'synthetic',
          validation_status: 'valid', generated_at: '2026-12-25T00:00:00Z',
        })
      }
      return persist(forecastResponse)
    }
    return response(forecastResponse)
  })
}

function renderRoute(path = '/freight-forecasting') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><AppRoutes /></MemoryRouter></QueryClientProvider>)
}

function ControlsHarness() {
  const [selection, setSelection] = React.useState<ForecastSelection>(INITIAL_SELECTION)
  const [startDate, setStartDate] = React.useState('2025-01-01')
  const [endDate, setEndDate] = React.useState(INITIAL_SELECTION.originDate)
  const [source, setSource] = React.useState<'research_csv' | 'database'>('research_csv')
  return <ForecastControls selection={selection} capabilities={capabilities} capabilitiesLoading={false} capabilitiesError={null}
    generating={false} historyStartDate={startDate} historyEndDate={endDate} historySource={source}
    onChange={setSelection} onReset={() => setSelection(INITIAL_SELECTION)} onRetryCapabilities={() => undefined} onGenerate={() => undefined}
    onHistoryRangeChange={(start, end) => { setStartDate(start); setEndDate(end) }} onHistorySourceChange={setSource} />
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('Freight Forecasting dashboard', () => {
  it('renders dashboard sections and separates API process from real forecast service availability', async () => {
    vi.stubGlobal('fetch', mockFetch())
    renderRoute()
    expect(await screen.findByRole('heading', { name: 'Freight Forecasting' })).toBeInTheDocument()
    for (const heading of ['Forecast controls', 'Freight rate outlook', 'Model performance', 'Forecast metadata', 'Forecast history', '30-day vs 60-day', 'Forecast interpretation']) {
      expect(screen.getByRole('heading', { name: heading })).toBeInTheDocument()
    }
    expect(await screen.findByText('API connected')).toBeInTheDocument()
    expect(await screen.findByText('12 verified research scenarios')).toBeInTheDocument()
    expect(await screen.findByText(/Checksummed research CSV · synthetic/)).toBeInTheDocument()
  })

  it('validates scenario combinations and only permits supported horizons', () => {
    expect(validateForecastSelection(INITIAL_SELECTION)).toEqual([])
    expect(validateForecastSelection({ ...INITIAL_SELECTION, routeId: 'AUS-HYD-HLD', vesselClass: 'Capesize', commodity: 'coking_coal' })).not.toEqual([])
    expect(validateForecastSelection({ ...INITIAL_SELECTION, horizonDays: 45 })).toContain('Choose a supported 30-day or 60-day horizon.')
    expect(validateForecastSelection({ ...INITIAL_SELECTION, originDate: '2026-01-01' })).toContain('Choose an origin date from 2021-01-01 through 2025-12-31.')
    expect(SUPPORTED_HORIZONS).toEqual([30, 60])
  })

  it('uses capability-backed dependent selectors and reset restores defaults', () => {
    render(<ControlsHarness />)
    fireEvent.change(screen.getByRole('combobox', { name: 'Shipping route' }), { target: { value: 'AUS-HYD-PRD' } })
    const vessel = screen.getByRole('combobox', { name: 'Vessel class' })
    expect(within(vessel).getAllByRole('option').map((option) => (option as HTMLOptionElement).value)).toEqual(['Capesize', 'Panamax', 'Supramax'])
    fireEvent.change(vessel, { target: { value: 'Panamax' } })
    const commodity = screen.getByRole('combobox', { name: 'Commodity' })
    expect(within(commodity).getAllByRole('option').map((option) => (option as HTMLOptionElement).value)).toEqual(['coking_coal', 'thermal_coal'])
    fireEvent.change(screen.getByRole('combobox', { name: 'Forecast horizon' }), { target: { value: '60' } })
    fireEvent.change(screen.getByLabelText('Forecast origin date'), { target: { value: '2024-04-01' } })
    fireEvent.click(screen.getByRole('button', { name: /reset filters/i }))
    expect(screen.getByRole('combobox', { name: 'Shipping route' })).toHaveValue(INITIAL_SELECTION.routeId)
    expect(screen.getByRole('combobox', { name: 'Vessel class' })).toHaveValue(INITIAL_SELECTION.vesselClass)
    expect(screen.getByRole('combobox', { name: 'Forecast horizon' })).toHaveValue(String(INITIAL_SELECTION.horizonDays))
    expect(screen.getByLabelText('Forecast origin date')).toHaveValue(INITIAL_SELECTION.originDate)
    expect(screen.getByLabelText('History end date')).toHaveValue(INITIAL_SELECTION.originDate)
    expect(screen.getByLabelText('Historical source')).toHaveValue('research_csv')
  })

  it('supports historical date filters and explicit source selection', () => {
    render(<ControlsHarness />)
    fireEvent.change(screen.getByLabelText('History start date'), { target: { value: '2025-06-01' } })
    fireEvent.change(screen.getByLabelText('History end date'), { target: { value: '2025-12-15' } })
    fireEvent.change(screen.getByLabelText('Historical source'), { target: { value: 'database' } })
    expect(screen.getByLabelText('History start date')).toHaveValue('2025-06-01')
    expect(screen.getByLabelText('History end date')).toHaveValue('2025-12-15')
    expect(screen.getByLabelText('Historical source')).toHaveValue('database')
  })

  it('generates and displays actual externally supplied forecast values and metadata', async () => {
    const fetchMock = mockFetch()
    vi.stubGlobal('fetch', fetchMock)
    renderRoute()
    const generate = await screen.findByRole('button', { name: 'Generate Forecast' })
    await waitFor(() => expect(generate).toBeEnabled())
    fireEvent.click(generate)
    expect(await screen.findByText(/Forecast response matches the current controls/)).toBeInTheDocument()
    const summary = screen.getByRole('region', { name: 'Forecast summary' })
    expect(within(summary).getByText('USD 17.25 USD/DMT')).toBeInTheDocument()
    expect(within(summary).getByText('USD 18.70 USD/DMT')).toBeInTheDocument()
    expect(within(summary).getByText('USD 28.10 USD/DMT')).toBeInTheDocument()
    expect(within(summary).getByText('USD 10.85 USD/DMT')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /single forecast target 2026-01-30/i })).toBeInTheDocument()
    expect(screen.getByText('quantile_models_capesize.interval_calibration.json')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/v1/forecasts'), expect.objectContaining({ method: 'POST' }))
    expect(await screen.findByText(/Server-saved · research demo history/i)).toBeInTheDocument()
    expect(await screen.findByText(/Forecast response matches the current controls/)).toHaveTextContent('Permanent history: Saved.')
  })

  it('compares 30-day and 60-day requests and shows saved server history', async () => {
    const fetchMock = mockFetch()
    vi.stubGlobal('fetch', fetchMock)
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:freightiq-test')
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    renderRoute()
    await screen.findByText('12 verified research scenarios')
    fireEvent.click(screen.getByRole('button', { name: 'Compare horizons' }))
    expect(await screen.findByText('60-day · 2026-03-01')).toBeInTheDocument()
    expect(screen.getByText('+0.80 USD/DMT')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Details' })).toHaveLength(2)
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')).toHaveLength(2)
    const exportComparison = screen.getByRole('button', { name: 'Export Comparison CSV' })
    expect(exportComparison).toBeEnabled()
    fireEvent.click(exportComparison)
    expect(await screen.findByText('Comparison CSV download started.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Export all/ }))
    expect(await screen.findByText('2 saved forecasts exported from complete history.')).toBeInTheDocument()
    fireEvent.click(screen.getAllByRole('button', { name: 'Details' })[0])
    expect(screen.getByRole('button', { name: 'Hide' })).toBeInTheDocument()
    expect(screen.getByText(/Model FreightIQ frozen Capesize-inclusive/)).toBeInTheDocument()
  })

  it('does not let a stale response replace data after the selected scenario changes', async () => {
    let resolveForecast: ((value: ReturnType<typeof response>) => void) | undefined
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/api/v1/health')) return Promise.resolve(response({ status: 'ok', service: 'freightiq-api', version: '0.1.0' }))
      if (url.endsWith('/api/v1/forecasts/capabilities')) return Promise.resolve(response({
        forecast_service_available: true, supported_scenarios: capabilities.supportedScenarios.map((scenario) => ({ route_id: scenario.routeId, vessel_class: scenario.vesselClass, commodity: scenario.commodity })), supported_horizons: [30, 60],
        earliest_observation_date: '2021-01-01', latest_observation_date: '2025-12-31', model_identifier: capabilities.modelIdentifier,
        model_sha256: capabilities.modelSha256, calibration_sha256: capabilities.calibrationSha256,
        feature_contract_sha256: capabilities.featureContractSha256, data_source_classification: 'synthetic',
        observation_source: capabilities.observationSource,
      }))
      return new Promise<ReturnType<typeof response>>((resolve) => { resolveForecast = resolve })
    })
    vi.stubGlobal('fetch', fetchMock)
    renderRoute()
    const generate = await screen.findByRole('button', { name: 'Generate Forecast' })
    await waitFor(() => expect(generate).toBeEnabled())
    fireEvent.click(generate)
    fireEvent.change(screen.getByRole('combobox', { name: 'Shipping route' }), { target: { value: 'AUS-HYD-PRD' } })
    resolveForecast?.(response({
      request_id: forecast.requestId, route_id: forecast.routeId, vessel_class: forecast.vesselClass, commodity: forecast.commodity,
      as_of_date: forecast.originDate, target_date: forecast.targetDate, horizon_days: 30, q10_raw: 17, q50_raw: 18,
      q90_raw: 29, q10_calibrated: 17, q50: 18, q90_calibrated: 29, rate_unit: 'USD/DMT', currency: 'USD',
      model_identifier: 'test', model_sha256: 'a'.repeat(64), calibration_provenance: 'calibration.json',
      calibration_sha256: 'b'.repeat(64), feature_contract_sha256: 'c'.repeat(64), observation_source: 'synthetic',
      latest_observation_date: '2025-12-31', data_classification: 'synthetic', validation_status: 'valid', generated_at: '2026-01-01T00:00:00Z',
    }))
    await waitFor(() => expect(screen.getByRole('combobox', { name: 'Shipping route' })).toHaveValue('AUS-HYD-PRD'))
    expect(screen.queryByText('USD 18.00 USD/DMT')).not.toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Forecast summary' })).toHaveTextContent('Not available')
  })

  it('blocks duplicate forecast submissions while one request is in flight', async () => {
    const baseFetch = mockFetch()
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === 'POST') return new Promise<ReturnType<typeof response>>(() => undefined)
      return baseFetch(input, init)
    })
    vi.stubGlobal('fetch', fetchMock)
    renderRoute()
    const generate = await screen.findByRole('button', { name: 'Generate Forecast' })
    await waitFor(() => expect(generate).toBeEnabled())
    fireEvent.click(generate)
    fireEvent.click(generate)
    await waitFor(() => expect(fetchMock.mock.calls.filter(([, init]) => init?.method === 'POST')).toHaveLength(1))
  })

  it('filters, paginates, refreshes, and restores saved forecast records', async () => {
    const fetchMock = mockFetch()
    vi.stubGlobal('fetch', fetchMock)
    renderRoute()
    const generate = await screen.findByRole('button', { name: 'Generate Forecast' })
    await waitFor(() => expect(generate).toBeEnabled())
    fireEvent.click(generate)
    expect(await screen.findByText(/Saved · synthetic/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Details' }))
    expect(screen.getByText(/Feature cutoff 2025-12-31/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Saved history horizon filter'), { target: { value: '60' } })
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => String(url).includes('horizon_days=60'))).toBe(true))
    await waitFor(() => expect(screen.queryByText(/Saved · synthetic/)).not.toBeInTheDocument())
    fireEvent.change(screen.getByLabelText('Saved history horizon filter'), { target: { value: '' } })
    expect(await screen.findByText(/Saved · synthetic/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))
    fireEvent.click(screen.getByRole('button', { name: 'Restore' }))
    expect(await screen.findByText(/Forecast response matches the current controls/)).toBeInTheDocument()
  })

  it('keeps a valid forecast visible when persistence fails and retries with the same idempotency key', async () => {
    const baseFetch = mockFetch()
    const keys: string[] = []
    let attempts = 0
    let saved: Record<string, unknown> | null = null
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('/api/v1/forecasts/runs?')) {
        return response({ items: saved ? [saved] : [], total: saved ? 1 : 0, limit: 20, offset: 0 })
      }
      if (init?.method === 'POST') {
        const result = await baseFetch(input, init)
        const payload = await result.json() as Record<string, unknown>
        const key = new Headers(init.headers).get('Idempotency-Key') ?? ''
        keys.push(key)
        attempts += 1
        if (attempts === 1) return response({ ...payload, persistence_status: 'unsaved', persistence_error: 'History unavailable; retry with the same key.' })
        saved = { ...payload, persistence_status: 'saved', persistence_error: null }
        return response(saved)
      }
      return baseFetch(input, init)
    })
    vi.stubGlobal('fetch', fetchMock)
    renderRoute()
    const generate = await screen.findByRole('button', { name: 'Generate Forecast' })
    await waitFor(() => expect(generate).toBeEnabled())
    fireEvent.click(generate)
    expect(await screen.findByText('Forecast not saved.')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Forecast summary' })).toHaveTextContent('USD 18.70 USD/DMT')
    fireEvent.click(screen.getByRole('button', { name: 'Retry save' }))
    expect(await screen.findByText(/Forecast response matches the current controls/)).toHaveTextContent('Permanent history: Saved.')
    expect(keys).toHaveLength(2)
    expect(keys[1]).toBe(keys[0])
    expect(await screen.findByText(/Saved · synthetic/)).toBeInTheDocument()
  })

  it('rejects malformed quantiles from an otherwise successful forecast response', async () => {
    const baseFetch = mockFetch()
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const result = await baseFetch(input, init)
      if (init?.method !== 'POST') return result
      const body = await result.json() as Record<string, unknown>
      return response({ ...body, q10_calibrated: 30, q50: 20, q90_calibrated: 40 })
    }))
    renderRoute()
    const generate = await screen.findByRole('button', { name: 'Generate Forecast' })
    await waitFor(() => expect(generate).toBeEnabled())
    fireEvent.click(generate)
    expect(await screen.findByText('Forecast response contained invalid or unordered quantiles.')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Forecast summary' })).toHaveTextContent('Not available')
  })

  it('shows a forecast error and retries the same supported request', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      if (String(input).endsWith('/api/v1/health')) return Promise.resolve(response({ status: 'ok', service: 'freightiq-api', version: '0.1.0' }))
      if (String(input).endsWith('/api/v1/forecasts/capabilities')) return Promise.resolve(mockFetch()('http://local/api/v1/forecasts/capabilities'))
      if (fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/api/v1/forecasts')).length === 1) {
        return Promise.resolve(response({ error: { code: 'stale_data', message: 'The selected origin is stale.' } }, false))
      }
      return Promise.resolve(mockFetch()('http://local/api/v1/forecasts'))
    })
    vi.stubGlobal('fetch', fetchMock)
    renderRoute()
    const generate = await screen.findByRole('button', { name: 'Generate Forecast' })
    await waitFor(() => expect(generate).toBeEnabled())
    fireEvent.click(generate)
    expect(await screen.findByText('The selected origin is stale.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry forecast' }))
    expect(await screen.findByText(/Forecast response matches the current controls/)).toBeInTheDocument()
  })

  it('shows capability loading failure and retries capabilities', async () => {
    let capabilityAttempts = 0
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      if (String(input).endsWith('/api/v1/health')) return Promise.resolve(response({ status: 'ok', service: 'freightiq-api', version: '0.1.0' }))
      if (String(input).endsWith('/api/v1/forecasts/capabilities')) {
        capabilityAttempts += 1
        if (capabilityAttempts === 1) return Promise.reject(new Error('offline'))
        return Promise.resolve(mockFetch()('http://local/api/v1/forecasts/capabilities'))
      }
      return Promise.resolve(response({}, false))
    })
    vi.stubGlobal('fetch', fetchMock)
    renderRoute()
    expect(await screen.findByRole('alert')).toHaveTextContent(/Unable to reach the forecast service/)
    fireEvent.click(screen.getByRole('button', { name: 'Retry capabilities' }))
    expect(await screen.findByText('12 verified research scenarios')).toBeInTheDocument()
  })

  it('shows honest summary, chart, history, and export empty states by default', async () => {
    vi.stubGlobal('fetch', mockFetch())
    renderRoute()
    const summary = screen.getByRole('region', { name: 'Forecast summary' })
    expect(within(summary).getAllByText('Not available')).toHaveLength(4)
    expect(await screen.findByText(/Checksummed research CSV · synthetic/)).toBeInTheDocument()
    expect(await screen.findByText('No saved forecasts yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Export filtered' })).toBeDisabled()
    expect(screen.getByRole('button', { name: /Export all/ })).toBeDisabled()
    expect(await screen.findByText('API connected')).toBeInTheDocument()
  })

  it('supports chart loading state and renders actual observations with a single target interval', () => {
    const { rerender } = render(<FreightTrendChart points={[]} loading />)
    expect(screen.getByText('Loading freight-rate observations…')).toBeInTheDocument()
    rerender(<FreightTrendChart points={[{ date: '2025-12-01', observedRate: 44.2 }, { date: '2025-12-31', observedRate: 47.4 }, { date: '2026-01-30', observedRate: null, forecastMedian: 48.4, forecastInterval: [2, 4.7] }]} originDate="2025-12-31" sourceLabel="Checksummed research CSV" dataClassification="synthetic" />)
    expect(screen.getByRole('img', { name: /historical observations and single forecast target/i })).toBeInTheDocument()
    expect(screen.getByText(/2026-01-30: no observed freight rate; forecast Q50 48.40, Q10 46.40, Q90 53.10 USD\/DMT/)).toBeInTheDocument()
    expect(screen.getByText(/Checksummed research CSV · synthetic/)).toBeInTheDocument()
  })

  it('shows externally supplied Q10/Q50/Q90 and interval width with units', () => {
    render(<ForecastSummary forecast={forecast} matchesSelection />)
    expect(screen.getByText('USD 17.25 USD/DMT')).toBeInTheDocument()
    expect(screen.getByText('USD 18.70 USD/DMT')).toBeInTheDocument()
    expect(screen.getByText('USD 28.10 USD/DMT')).toBeInTheDocument()
    expect(screen.getByText('USD 10.85 USD/DMT')).toBeInTheDocument()
    expect(screen.getByText('2026-01-30 · matches current controls')).toBeInTheDocument()
  })

  it('keeps absent historical model metrics as Not available rather than zero', () => {
    render(<ModelPerformance metrics={[{
      horizonDays: 30, rows: null, q10Pinball: null, q50Pinball: null, q90Pinball: null,
      mae: null, rmse: null, mape: null, intervalCoverage: null, intervalWidth: null,
    }]} />)
    expect(screen.getByText(/rows: Not available/)).toBeInTheDocument()
    expect(within(screen.getByRole('table')).getAllByText('Not available')).toHaveLength(16)
    expect(within(screen.getByRole('table')).queryByText('0.00')).not.toBeInTheDocument()
  })

  it('shows API unavailable while forecast capability state stays separate', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('connection refused')))
    renderRoute()
    expect(await screen.findByText('API unavailable')).toBeInTheDocument()
    expect(await screen.findByRole('alert')).toHaveTextContent(/Unable to reach the forecast service/)
    expect(screen.getByRole('button', { name: 'Retry capabilities' })).toBeInTheDocument()
  })

  it('reports database history unavailability without silently switching to CSV', async () => {
    const fallback = mockFetch()
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input).includes('/api/v1/forecasts/history?') && String(input).includes('source=database')) {
        return response({ error: { code: 'historical_source_unavailable', message: 'The explicitly selected database historical source is unavailable. Select another source to retry; no fallback was used.' } }, false)
      }
      return fallback(input)
    })
    vi.stubGlobal('fetch', fetchMock)
    renderRoute()
    await screen.findByText(/Checksummed research CSV · synthetic/)
    fireEvent.change(screen.getByLabelText('Historical source'), { target: { value: 'database' } })
    expect(await screen.findByText(/explicitly selected database historical source is unavailable/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Use research CSV explicitly' })).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('source=database'))).toBe(true)
  })

  it('does not attach a stale historical response to a newly selected scenario', async () => {
    let resolveOldHistory: ((value: ReturnType<typeof response>) => void) | undefined
    const defaultFetch = mockFetch()
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/api/v1/health') || url.endsWith('/api/v1/forecasts/capabilities')) return defaultFetch(input)
      if (url.includes('/api/v1/forecasts/history?')) {
        const query = new URL(url, 'http://local').searchParams
        if (query.get('route_id') === 'AUS-HYD-HLD') {
          return new Promise<ReturnType<typeof response>>((resolve) => { resolveOldHistory = resolve })
        }
        return Promise.resolve(response({
          route_id: query.get('route_id'), vessel_class: query.get('vessel_class'), commodity: query.get('commodity'),
          requested_start_date: query.get('start_date'), requested_end_date: query.get('end_date'),
          available_start_date: '2021-01-01', available_end_date: '2025-12-31', observation_count: 1,
          observations: [{ assessment_date: '2025-12-31', freight_rate: 19.1, currency: 'USD', rate_unit: 'USD/DMT', source_identity: 'new-scenario', data_classification: 'synthetic' }],
          assessment_date: '2025-12-31', currency: 'USD', rate_unit: 'USD/DMT', source: 'research_csv',
          source_identity: ['new-scenario'], data_classification: 'synthetic', index_classification: 'synthetic_proxy_not_historical_observation',
          latest_available_observation_date: '2025-12-31', assessed_at: '2026-12-25T00:00:00Z', freshness: 'historical_snapshot',
        }))
      }
      return Promise.resolve(response({}, false))
    })
    vi.stubGlobal('fetch', fetchMock)
    renderRoute()
    await waitFor(() => expect(resolveOldHistory).toBeDefined())
    fireEvent.change(screen.getByRole('combobox', { name: 'Shipping route' }), { target: { value: 'AUS-HYD-PRD' } })
    expect(await screen.findByText(/1 synthetic observation · latest/)).toBeInTheDocument()
    resolveOldHistory?.(response({
      route_id: 'AUS-HYD-HLD', vessel_class: 'Handymax', commodity: 'thermal_coal',
      requested_start_date: '2025-01-01', requested_end_date: '2025-12-31', available_start_date: '2021-01-01', available_end_date: '2025-12-31',
      observation_count: 365, observations: [], assessment_date: '2025-12-31', currency: 'USD', rate_unit: 'USD/DMT',
      source: 'research_csv', source_identity: ['old-scenario'], data_classification: 'synthetic',
      index_classification: 'synthetic_proxy_not_historical_observation', latest_available_observation_date: '2025-12-31',
      assessed_at: '2026-12-25T00:00:00Z', freshness: 'historical_snapshot',
    }))
    expect(screen.getByText(/1 synthetic observation · latest/)).toBeInTheDocument()
    expect(screen.queryByText(/365 synthetic observations · latest/)).not.toBeInTheDocument()
  })

  it('keeps the other dashboard routes available', async () => {
    for (const [path, heading] of [
      ['/executive-overview', 'Executive Overview'],
      ['/vessel-optimization', 'Vessel & Berth Optimization'],
      ['/system-monitoring', 'Data & System Monitoring'],
    ]) {
      const { unmount } = renderRoute(path)
      expect(await screen.findByRole('heading', { name: heading })).toBeInTheDocument()
      unmount()
      cleanup()
    }
  })
})
