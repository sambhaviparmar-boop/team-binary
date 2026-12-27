import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Database, Info } from 'lucide-react'
import { ApiStatusPanel } from '../../components/ApiStatusPanel'
import { useApiHealth } from '../../hooks/useApiHealth'
import { ForecastApiError, getAllForecastRuns, getForecastCapabilities, getForecastMetrics, getForecastRuns, getHistoricalSeries, requestForecast } from '../../services/forecastApi'
import { ForecastControls } from './ForecastControls'
import { ForecastHistory } from './ForecastHistory'
import { exportForecastRecords } from '../../utils/forecastHistoryExport'
import { ForecastMetadata } from './ForecastMetadata'
import { ForecastComparison } from './ForecastComparison'
import { ForecastInterpretation } from './ForecastInterpretation'
import { DataFreshness } from './DataFreshness'
import { ForecastSummary } from './ForecastSummary'
import { ModelPerformance } from './ModelPerformance'
import { INITIAL_SELECTION } from './forecast-reference'
import type { ForecastMetrics, ForecastResult, ForecastRunFilters, ForecastSelection, FreightChartPoint, HistoricalSource } from '../../types/forecast-types'
import './freightForecasting.css'

const LazyFreightTrendChart = lazy(() => import('./FreightTrendChart').then((module) => ({ default: module.FreightTrendChart })))

type ForecastRequestState = 'idle' | 'loading' | 'success' | 'error'

function sameSelection(forecast: ForecastResult | null, selection: ForecastSelection) {
  return Boolean(forecast && forecast.routeId === selection.routeId
    && forecast.vesselClass === selection.vesselClass && forecast.commodity === selection.commodity
    && forecast.originDate === selection.originDate && forecast.horizonDays === selection.horizonDays)
}

export function FreightForecasting() {
  const [selection, setSelection] = useState<ForecastSelection>(INITIAL_SELECTION)
  const [historyStartDate, setHistoryStartDate] = useState('2025-01-01')
  const [historyEndDate, setHistoryEndDate] = useState(INITIAL_SELECTION.originDate)
  const [historySource, setHistorySource] = useState<HistoricalSource>('research_csv')
  const [forecast, setForecast] = useState<ForecastResult | null>(null)
  const [forecastState, setForecastState] = useState<ForecastRequestState>('idle')
  const [forecastError, setForecastError] = useState<string | null>(null)
  const [runFilters, setRunFilters] = useState<ForecastRunFilters>({})
  const [runOffset, setRunOffset] = useState(0)
  const [exportingHistory, setExportingHistory] = useState<'filtered' | 'complete' | null>(null)
  const [comparison, setComparison] = useState<ForecastResult[]>([])
  const [comparisonState, setComparisonState] = useState<ForecastRequestState>('idle')
  const [comparisonError, setComparisonError] = useState<string | null>(null)
  const requestSequence = useRef(0)
  const activeRequest = useRef<AbortController | null>(null)
  const comparisonSequence = useRef(0)
  const activeComparison = useRef<AbortController | null>(null)
  const queryClient = useQueryClient()
  const health = useApiHealth()
  const capabilitiesQuery = useQuery({
    queryKey: ['forecast-capabilities'],
    queryFn: ({ signal }) => getForecastCapabilities(signal),
    retry: false,
    staleTime: Infinity,
  })
  const capabilities = capabilitiesQuery.data
  const metricSegment: ForecastMetrics['modelSegment'] = selection.vesselClass === 'Capesize' ? 'capesize' : 'non_capesize'
  const metricsQuery = useQuery({
    queryKey: ['forecast-metrics', metricSegment],
    queryFn: ({ signal }) => getForecastMetrics(metricSegment, signal),
    retry: false,
    staleTime: Infinity,
  })
  const matchesCurrentSelection = sameSelection(forecast, selection)
  const historyQuery = useQuery({
    queryKey: ['historical-observations', selection.routeId, selection.vesselClass, selection.commodity, historyStartDate, historyEndDate, historySource],
    queryFn: ({ signal }) => getHistoricalSeries(selection, historyStartDate, historyEndDate, historySource, signal),
    enabled: capabilities?.forecastServiceAvailable === true && Boolean(historyStartDate && historyEndDate && historyStartDate <= historyEndDate && historyEndDate <= selection.originDate),
    retry: false,
    staleTime: 0,
  })
  const forecastRunsQuery = useQuery({
    queryKey: ['forecast-runs', runFilters, runOffset],
    queryFn: ({ signal }) => getForecastRuns(runFilters, 20, runOffset, signal),
    enabled: capabilities?.forecastServiceAvailable === true,
    retry: false,
    staleTime: 0,
    refetchOnWindowFocus: true,
  })
  const historySeries = historyQuery.data
  const historyMatchesControls = Boolean(historySeries
    && historySeries.routeId === selection.routeId
    && historySeries.vesselClass === selection.vesselClass
    && historySeries.commodity === selection.commodity
    && historySeries.requestedStartDate === historyStartDate
    && historySeries.requestedEndDate === historyEndDate
    && historySeries.source === historySource)
  const matchingForecast = matchesCurrentSelection ? forecast : null
  const chartPoints: FreightChartPoint[] = historyMatchesControls && historySeries
    ? historySeries.observations.map((observation) => ({ date: observation.assessmentDate, observedRate: observation.freightRate }))
    : []
  if (matchingForecast && historyMatchesControls && historySeries) {
    if (!chartPoints.some((point) => point.date === matchingForecast.originDate)) {
      chartPoints.push({ date: matchingForecast.originDate, observedRate: null })
    }
    chartPoints.push({
      date: matchingForecast.targetDate,
      observedRate: null,
      forecastMedian: matchingForecast.q50,
      forecastInterval: [matchingForecast.q50 - matchingForecast.q10, matchingForecast.q90 - matchingForecast.q50],
    })
    chartPoints.sort((left, right) => left.date.localeCompare(right.date))
  }

  const changeSelection = useCallback((next: ForecastSelection) => {
    requestSequence.current += 1
    activeRequest.current?.abort()
    activeRequest.current = null
    comparisonSequence.current += 1
    activeComparison.current?.abort()
    activeComparison.current = null
    setForecastState((current) => current === 'loading' ? (forecast ? 'success' : 'idle') : current)
    setForecastError(null)
    setComparison([])
    setComparisonError(null)
    setComparisonState('idle')
    setSelection(next)
    setHistoryEndDate((end) => end > next.originDate ? next.originDate : end)
    setHistoryStartDate((start) => start > next.originDate ? next.originDate : start)
  }, [forecast])

  const changeHistoryRange = useCallback((start: string, end: string) => {
    const boundedEnd = end > selection.originDate ? selection.originDate : end
    const boundedStart = start > boundedEnd ? boundedEnd : start
    setHistoryStartDate(boundedStart)
    setHistoryEndDate(boundedEnd)
  }, [selection.originDate])

  const resetDashboard = useCallback(() => {
    changeSelection(INITIAL_SELECTION)
    setHistoryStartDate('2025-01-01')
    setHistoryEndDate(INITIAL_SELECTION.originDate)
    setHistorySource('research_csv')
  }, [changeSelection])

  const generateForecast = useCallback(async (requestedSelection: ForecastSelection = selection, retryKey?: string) => {
    if (activeRequest.current) return
    const controller = new AbortController()
    activeRequest.current = controller
    const sequence = ++requestSequence.current
    const idempotencyKey = retryKey ?? crypto.randomUUID()
    setForecastState('loading')
    setForecastError(null)
    try {
      const result = await requestForecast(requestedSelection, controller.signal, idempotencyKey)
      if (sequence !== requestSequence.current || controller.signal.aborted) return
      setForecast(result)
      setForecastState('success')
      await queryClient.invalidateQueries({ queryKey: ['forecast-runs'] })
    } catch (error) {
      if (sequence !== requestSequence.current || controller.signal.aborted) return
      setForecastError(error instanceof ForecastApiError ? error.message : 'Forecast request failed. Retry the request.')
      setForecastState('error')
    } finally {
      if (sequence === requestSequence.current) activeRequest.current = null
    }
  }, [selection, queryClient])

  const compareHorizons = useCallback(async () => {
    if (activeComparison.current) return
    const controller = new AbortController()
    activeComparison.current = controller
    const sequence = ++comparisonSequence.current
    const request = { ...selection, horizonDays: 30 }
    setComparisonState('loading')
    setComparisonError(null)
    setComparison([])
    try {
      const results = await Promise.all([
        requestForecast(request, controller.signal),
        requestForecast({ ...request, horizonDays: 60 }, controller.signal),
      ])
      if (sequence !== comparisonSequence.current || controller.signal.aborted) return
      setComparison(results)
      setComparisonState('success')
      await queryClient.invalidateQueries({ queryKey: ['forecast-runs'] })
    } catch (error) {
      if (sequence !== comparisonSequence.current || controller.signal.aborted) return
      setComparisonError(error instanceof ForecastApiError ? error.message : 'Horizon comparison failed. Retry the request.')
      setComparisonState('error')
    } finally {
      if (sequence === comparisonSequence.current) activeComparison.current = null
    }
  }, [selection, queryClient])

  const restoreForecast = useCallback((restored: ForecastResult) => {
    const restoredSelection = { routeId: restored.routeId, vesselClass: restored.vesselClass, commodity: restored.commodity, originDate: restored.originDate, horizonDays: restored.horizonDays }
    changeSelection(restoredSelection)
    if (restored.persistenceStatus === 'unsaved' && restored.idempotencyKey) {
      void generateForecast(restoredSelection, restored.idempotencyKey)
      return
    }
    setForecast(restored)
    setForecastState('success')
    setForecastError(null)
  }, [changeSelection, generateForecast])

  const exportHistory = useCallback(async (kind: 'filtered' | 'complete') => {
    setExportingHistory(kind)
    try {
      const records = await getAllForecastRuns(kind === 'filtered' ? runFilters : {})
      exportForecastRecords(records, kind)
      return records.length
    } finally {
      setExportingHistory(null)
    }
  }, [runFilters])

  useEffect(() => () => {
    requestSequence.current += 1
    activeRequest.current?.abort()
    comparisonSequence.current += 1
    activeComparison.current?.abort()
  }, [])

  const capabilityError = capabilitiesQuery.error
    ? capabilitiesQuery.error instanceof ForecastApiError ? capabilitiesQuery.error.message : 'Forecast capabilities are unavailable. Retry the request.'
    : null
  const successfulQueryTimes = [health.dataUpdatedAt, capabilitiesQuery.dataUpdatedAt, historyQuery.dataUpdatedAt, metricsQuery.dataUpdatedAt].filter((value) => value > 0)
  const lastSuccessfulApiRetrieval = successfulQueryTimes.length ? Math.max(...successfulQueryTimes) : null

  return (
    <main className="page freight-dashboard">
      <header className="freight-dashboard-header">
        <div>
          <p className="forecast-eyebrow">SYNTHETIC RESEARCH BENCHMARK · FROZEN 30/60-DAY MODEL</p>
          <h1>Freight Forecasting</h1>
          <p className="freight-dashboard-description">Generate a horizon-specific freight estimate using the verified frozen LightGBM model and checksummed research observations.</p>
        </div>
        <div className="freight-header-status">
          <ApiStatusPanel health={health} />
          <div className="data-availability-card">
            <span className={`availability-dot ${capabilities?.forecastServiceAvailable ? 'available' : 'unavailable'}`} />
            <span><strong>Forecast service</strong><small>{capabilitiesQuery.isLoading
              ? 'Checking model and research source…'
              : capabilityError ? 'Unavailable · see controls to retry'
                : `${capabilities?.supportedScenarios.length ?? 0} verified research scenarios`}</small></span>
          </div>
        </div>
      </header>

      <div className="forecast-boundary-banner" role="note">
        <Info size={17} aria-hidden="true" />
        <p><strong>Evidence boundary:</strong> forecasts use synthetic research CSV observations and are not live-market or operational predictions. API process health and forecast-model availability are reported separately.</p>
      </div>

      <ForecastControls
        selection={selection}
        capabilities={capabilities}
        capabilitiesLoading={capabilitiesQuery.isLoading}
        capabilitiesError={capabilityError}
        generating={forecastState === 'loading'}
        historyStartDate={historyStartDate}
        historyEndDate={historyEndDate}
        historySource={historySource}
        onChange={changeSelection}
        onReset={resetDashboard}
        onRetryCapabilities={() => { void capabilitiesQuery.refetch() }}
        onGenerate={() => { void generateForecast() }}
        onHistoryRangeChange={changeHistoryRange}
        onHistorySourceChange={setHistorySource}
      />
      <div className="forecast-data-state" aria-label="Forecast data availability">
        <div><Database size={16} aria-hidden="true" /><span><strong>Forecast model</strong><small>{capabilities?.forecastServiceAvailable ? 'Available · frozen 30/60-day model' : 'Checking or unavailable'}</small></span></div>
        <div><span className={`availability-dot ${historyQuery.isError ? 'unavailable' : historySeries ? 'available' : 'unavailable'}`} /><span><strong>Historical observations</strong><small>{historyQuery.isFetching ? 'Loading selected source…' : historyQuery.isError ? `${historySource === 'database' ? 'Database' : 'Research CSV'} unavailable · no fallback used` : historySeries ? `${historySeries.observationCount.toLocaleString()} ${historySeries.dataClassification} ${historySeries.observationCount === 1 ? 'observation' : 'observations'} · latest ${historySeries.latestAvailableObservationDate}` : 'Waiting for source selection'}</small></span></div>
      </div>

      {forecastState === 'loading' && <p className="forecast-request-state" role="status">Generating one horizon-specific forecast from the frozen research model…</p>}
      {forecastState === 'error' && <div className="forecast-request-error" role="alert">
        <span>{forecastError ?? 'Forecast request failed.'}</span>
        <button className="forecast-secondary-button" type="button" onClick={() => { void generateForecast() }}>Retry forecast</button>
      </div>}
      {forecast && forecastState !== 'error' && <p className="forecast-request-state" role="status">
        {matchesCurrentSelection ? 'Forecast response matches the current controls.' : `Showing the previous response for ${forecast.routeId} · ${forecast.vesselClass} · ${forecast.commodity} · ${forecast.horizonDays} days; current controls differ.`}
        {' '}Permanent history: <strong>{forecast.persistenceStatus === 'saved' ? 'Saved' : 'Not saved'}</strong>.
      </p>}
      {historyQuery.error && <div className="forecast-request-error" role="alert">
        <span>{historyQuery.error instanceof ForecastApiError ? historyQuery.error.message : 'Historical observations are unavailable. No source fallback was used.'}</span>
        {historySource === 'database' && <button className="forecast-secondary-button" type="button" onClick={() => setHistorySource('research_csv')}>Use research CSV explicitly</button>}
        <button className="forecast-secondary-button" type="button" onClick={() => { void historyQuery.refetch() }}>Retry selected source</button>
      </div>}
      <ForecastSummary forecast={forecast} matchesSelection={matchesCurrentSelection} />
      <ForecastInterpretation forecast={matchesCurrentSelection ? forecast : null} />

      <ForecastComparison results={comparison} loading={comparisonState === 'loading'} error={comparisonError}
        onCompare={() => { void compareHorizons() }} disabled={!capabilities?.forecastServiceAvailable} />

      <DataFreshness capabilities={capabilities} selection={selection} forecast={forecast} forecastMatchesSelection={matchesCurrentSelection}
        history={historySeries} historyMatchesSelection={historyMatchesControls} historyLoading={historyQuery.isFetching}
        historyError={historyQuery.isError} lastSuccessfulApiRetrieval={lastSuccessfulApiRetrieval} />

      <div className="forecast-content-grid">
        <div className="forecast-main-column">
          <Suspense fallback={<section className="forecast-panel chart-panel" role="status">Loading freight chart…</section>}>
            <LazyFreightTrendChart points={chartPoints} loading={historyQuery.isFetching && !historySeries}
              rateUnit={historySeries?.rateUnit ?? 'USD/DMT'} originDate={selection.originDate}
              sourceLabel={historySeries?.source === 'database' ? 'Approved read-only PostgreSQL historical data' : historySeries ? 'Checksummed research CSV' : undefined}
              dataClassification={historySeries?.dataClassification} />
          </Suspense>
          <ModelPerformance evidence={metricsQuery.data} loading={metricsQuery.isLoading} error={metricsQuery.error instanceof ForecastApiError ? metricsQuery.error.message : metricsQuery.error ? 'API unavailable or evidence invalid.' : null} />
        </div>
        <div className="forecast-side-column">
          <ForecastMetadata selection={selection} forecast={forecast} capabilities={capabilities} matchesSelection={matchesCurrentSelection} />
          <ForecastHistory records={forecastRunsQuery.data?.items ?? []} total={forecastRunsQuery.data?.total ?? 0} limit={forecastRunsQuery.data?.limit ?? 20} offset={forecastRunsQuery.data?.offset ?? runOffset}
            filters={runFilters} loading={forecastRunsQuery.isFetching} error={forecastRunsQuery.error instanceof ForecastApiError ? forecastRunsQuery.error.message : forecastRunsQuery.error ? 'Saved forecast history is unavailable.' : null}
            unsaved={forecast?.persistenceStatus === 'unsaved' ? forecast : null} exporting={exportingHistory}
            onFiltersChange={(filters) => { setRunFilters(filters); setRunOffset(0) }} onPageChange={setRunOffset}
            onRefresh={() => { void forecastRunsQuery.refetch() }} onRestore={restoreForecast} onExport={exportHistory} />
        </div>
      </div>
      <p className="forecast-footer-note">Forecast results contain one supported horizon target only. Comparison outputs are independent horizon requests. Saved history is retained in the isolated Sprint 4 database; an unsaved valid forecast remains visible with an explicit retry action.</p>
    </main>
  )
}
