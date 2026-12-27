import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ForecastSnapshot } from './ForecastSnapshot'
import { isForecastPayload, loadHistoricalForecast } from './overviewApi'
import type { ForecastOverviewResponse, ScenarioForecast } from './overviewApi'
import { ResearchChart } from './ResearchChart'

vi.mock('../../components/Plot', () => ({
  Plot: ({ data, dates, label }: { data: { x?: string[]; y?: number[]; error_y?: unknown }[]; dates: { date: string }[]; label: string }) => (
    <div
      data-testid="plot-mock"
      data-traces={data.length}
      data-has-error-y={String(data.some(t => Boolean(t.error_y)))}
      data-last-date={dates.at(-1)?.date ?? ''}
      aria-label={label}
    />
  ),
}))

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const baseForecast: ScenarioForecast = {
  forecast_id: 'fc-1',
  route_id: 'AUS-HYD-PRD',
  origin_port: 'Hay Point',
  destination_port: 'Paradip',
  vessel_class: 'Capesize',
  commodity: 'thermal_coal',
  horizon_days: 30,
  forecast_origin: '2026-01-01',
  observation_cutoff: '2025-12-31',
  target_date: '2026-01-31',
  q10: 14.92,
  q50: 16.94,
  q90: 28.10,
  raw_quantile_crossing: false,
  rate_unit: 'USD/DMT',
}

const validPayload: ForecastOverviewResponse = {
  provenance: {
    source: 'research_csv',
    mode: 'on_demand_historical_inference',
    classification: 'HISTORICAL_SYNTHETIC_BENCHMARK',
    rate_unit: 'USD/DMT',
    operational_ready: false,
    read_at_utc: '2026-12-27T10:00:00Z',
    model_version: 'freightiq-capesize-frozen-30-60-v1',
    model_checksum: 'm'.repeat(64),
    calibration_checksum: 'c'.repeat(64),
    input_snapshot_checksum: 'i'.repeat(64),
    stale: true,
    historical_age_days: 361,
    warnings: ['Retrospective synthetic model output.'],
  },
  forecast_origin: '2026-01-01',
  observation_cutoff: '2025-12-31',
  target_date: '2026-01-31',
  forecasts: [
    baseForecast,
    { ...baseForecast, forecast_id: 'fc-2', vessel_class: 'Panamax', q10: 16.0, q50: 18.5, q90: 24.0 },
  ],
  evaluation: {
    status: 'verified',
    period: '2025_previously_inspected_test',
    calibration_method: 'vessel_horizon',
    segment: 'vessel_class',
    segment_value: 'Capesize',
    horizon_days: 30,
    sample_count: 1340,
    q50_mape_pct: 6.71,
    empirical_coverage_pct: 94.63,
    interval_width_usd_dmt: 11.90,
    mape_definition: 'Q50 MAPE',
    scope_note: '2025 retrospective synthetic holdout across all Capesize scenarios (1340 rows); not route-specific.',
  },
  status: 'ready',
}

describe('Historical ForecastSnapshot & ResearchChart overlay', () => {
  it('validates forecast runtime contracts and rejects crossing quantiles, bad horizons, or rolling_research', () => {
    expect(isForecastPayload(validPayload)).toBe(true)
    const badQuantile = structuredClone(validPayload)
    badQuantile.forecasts[0].q10 = 99
    expect(isForecastPayload(badQuantile)).toBe(false)

    const badSource = structuredClone(validPayload) as unknown as { provenance: { source: string } }
    badSource.provenance.source = 'rolling_research'
    expect(isForecastPayload(badSource)).toBe(false)

    const badHorizon = structuredClone(validPayload) as unknown as { forecasts: { horizon_days: number }[] }
    badHorizon.forecasts[0].horizon_days = 45
    expect(isForecastPayload(badHorizon)).toBe(false)
  })

  it('renders Q10/Q50/Q90, origin/cutoff/target, scenario selector, evaluation scope, and retrospective warnings', async () => {
    const onHorizon = vi.fn()
    const onOrigin = vi.fn()
    const onSelect = vi.fn()
    const onSubmit = vi.fn()
    render(
      <ForecastSnapshot
        state={{ status: 'ready', data: validPayload, error: null }}
        horizon={30}
        origin="2026-01-01"
        selectedForecast={baseForecast}
        onHorizonChange={onHorizon}
        onOriginChange={onOrigin}
        onSelectForecastId={onSelect}
        onSubmit={onSubmit}
        onReset={vi.fn()}
        onRetry={vi.fn()}
      />,
    )
    expect(screen.getByText('$14.92')).toBeTruthy()
    expect(screen.getByText('$16.94')).toBeTruthy()
    expect(screen.getByText('$28.10')).toBeTruthy()
    expect(screen.getByText('2026-01-01')).toBeTruthy()
    expect(screen.getByText('2025-12-31')).toBeTruthy()
    expect(screen.getByText('2026-01-31 / 30 days')).toBeTruthy()
    expect(screen.getByText(/Retrospective synthetic model output/)).toBeTruthy()
    expect(screen.getByText(/6.71%/)).toBeTruthy()
    expect(screen.getByText(/94.63%/)).toBeTruthy()
    expect(screen.getByText(/not route-specific/)).toBeTruthy()

    await userEvent.selectOptions(screen.getByLabelText('Horizon'), '60')
    expect(onHorizon).toHaveBeenCalledWith(60)
    await userEvent.selectOptions(screen.getByLabelText(/Forecast scenario/), 'fc-2')
    expect(onSelect).toHaveBeenCalledWith('fc-2')
    await userEvent.click(screen.getByRole('button', { name: 'Run forecast' }))
    expect(onSubmit).toHaveBeenCalled()
  })

  it('renders loading, empty, and error states with retry without retaining prior values', async () => {
    const onRetry = vi.fn()
    const { rerender } = render(
      <ForecastSnapshot
        state={{ status: 'loading', data: null, error: null }}
        horizon={30} origin="" selectedForecast={null}
        onHorizonChange={vi.fn()} onOriginChange={vi.fn()} onSelectForecastId={vi.fn()}
        onSubmit={vi.fn()} onReset={vi.fn()} onRetry={onRetry}
      />,
    )
    expect(screen.getByText('Generating retrospective forecast')).toBeTruthy()
    expect(screen.queryByText('$16.94')).toBeNull()

    rerender(
      <ForecastSnapshot
        state={{ status: 'empty', data: { ...validPayload, forecasts: [], status: 'empty' }, error: null }}
        horizon={30} origin="" selectedForecast={null}
        onHorizonChange={vi.fn()} onOriginChange={vi.fn()} onSelectForecastId={vi.fn()}
        onSubmit={vi.fn()} onReset={vi.fn()} onRetry={onRetry}
      />,
    )
    expect(screen.getByText('Not Available')).toBeTruthy()

    rerender(
      <ForecastSnapshot
        state={{ status: 'error', data: null, error: { code: 'FORECAST_RUNTIME_UNAVAILABLE', message: 'Runtime missing.' } }}
        horizon={30} origin="" selectedForecast={null}
        onHorizonChange={vi.fn()} onOriginChange={vi.fn()} onSelectForecastId={vi.fn()}
        onSubmit={vi.fn()} onReset={vi.fn()} onRetry={onRetry}
      />,
    )
    expect(screen.getByRole('alert').textContent).toContain('FORECAST_RUNTIME_UNAVAILABLE')
    await userEvent.click(screen.getByRole('button', { name: 'Retry forecast' }))
    expect(onRetry).toHaveBeenCalled()
  })

  it('overlays discrete Q10-Q90 interval at target_date only for single-scenario historical charts', async () => {
    const trend = [{ date: '2025-12-31', rate: 17.5, count: 1, start: '2025-12-31', end: '2025-12-31', days: 1, bdi: 2000, bpi: 1500 }]
    const { rerender } = render(
      <ResearchChart trend={trend} single={true} research={false} period="day" forecast={baseForecast} />,
    )
    await waitFor(() => expect(screen.getByTestId('plot-mock').getAttribute('data-traces')).toBe('2'))
    expect(screen.getByTestId('plot-mock').getAttribute('data-has-error-y')).toBe('true')
    expect(screen.getByTestId('plot-mock').getAttribute('data-last-date')).toBe('2026-01-31')

    // Multi-scenario aggregate never attaches a single-scenario forecast
    rerender(<ResearchChart trend={trend} single={false} research={false} period="day" forecast={baseForecast} />)
    expect(screen.getByTestId('plot-mock').getAttribute('data-traces')).toBe('1')
    expect(screen.getByTestId('plot-mock').getAttribute('data-has-error-y')).toBe('false')

    // Rolling research never attaches historical inference overlay
    rerender(<ResearchChart trend={trend} single={true} research={true} period="day" forecast={baseForecast} />)
    expect(screen.getByTestId('plot-mock').getAttribute('data-traces')).toBe('1')
  })
})

it('rejects impossible dates and incorrect cutoff or target arithmetic', () => {
  for (const [field,value] of [['forecast_origin','2026-02-30'],['observation_cutoff','2025-12-30'],['target_date','2026-02-01']]) {
    const payload=structuredClone(validPayload)
    Object.assign(payload.forecasts[0],{[field]:value})
    expect(isForecastPayload(payload)).toBe(false)
  }
})
it('rejects responses for a different active source, horizon, origin or scenario',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify(validPayload))))
  const base={source:'research_csv' as const,horizon:30 as const,origin:'2026-01-01',route:'all',vessel:'all',commodity:'all'}
  for(const patch of [{source:'postgresql' as const},{horizon:60 as const},{origin:'2025-12-01'},{route:'wrong'},{vessel:'Handymax'},{commodity:'wrong'}]){
    await expect(loadHistoricalForecast({...base,...patch},new AbortController().signal)).rejects.toThrow()
  }
})
