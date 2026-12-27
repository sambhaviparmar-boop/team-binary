import type { ForecastCapabilities, ForecastMetrics, ForecastResult, ForecastRunFilters, ForecastRunPage, ForecastSelection, HistoricalSeries, HistoricalSource } from '../types/forecast-types'

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
const timeoutMs = 120_000

export class ForecastApiError extends Error {
  constructor(readonly code: string, message: string) {
    super(message)
    this.name = 'ForecastApiError'
  }
}

type ApiForecastCapabilities = {
  forecast_service_available: boolean
  supported_scenarios: ApiForecastScenario[]
  supported_horizons: number[]
  earliest_observation_date: string
  latest_observation_date: string
  model_identifier: string
  model_sha256: string
  calibration_sha256: string | null
  feature_contract_sha256: string
  data_source_classification: string
  observation_source: string
}

type ApiForecastScenario = { route_id: string; vessel_class: string; commodity: string }

type ApiForecastResult = {
  request_id: string
  route_id: string
  vessel_class: string
  commodity: string
  as_of_date: string
  target_date: string
  horizon_days: number
  q10_raw: number | string
  q50_raw: number | string
  q90_raw: number | string
  q10_calibrated: number | string
  q50: number | string
  q90_calibrated: number | string
  rate_unit: string
  currency: string
  model_identifier: string
  model_sha256: string
  calibration_provenance: string
  calibration_sha256: string | null
  feature_contract_sha256: string
  observation_source: string
  latest_observation_date: string
  data_classification: string
  validation_status: string
  generated_at: string
  idempotency_key?: string | null
  persistence_status?: 'saved' | 'unsaved'
  persistence_error?: string | null
}

type ApiForecastRuns = { items: ApiForecastResult[]; total: number; limit: number; offset: number }

type ApiHistoricalSeries = {
  route_id: string
  vessel_class: string
  commodity: string
  requested_start_date: string
  requested_end_date: string
  available_start_date: string
  available_end_date: string
  observation_count: number
  observations: Array<{
    assessment_date: string
    freight_rate: number
    currency: string
    rate_unit: string
    source_identity: string
    data_classification: string
  }>
  assessment_date: string
  currency: string
  rate_unit: string
  source: HistoricalSource
  source_identity: string[]
  data_classification: string
  index_classification: string
  latest_available_observation_date: string
  assessed_at: string
  freshness: string
}

type ApiForecastMetrics = {
  model_identifier: string
  model_segment: ForecastMetrics['modelSegment']
  evaluation_split: string
  evaluation_start_date: string
  evaluation_end_date: string
  source_artifact: string
  data_classification: 'synthetic'
  rate_unit: 'USD/DMT'
  metrics: Array<{
    horizon_days: 30 | 60
    rows: number
    q10_pinball: number
    q50_pinball: number
    q90_pinball: number
    q50_mae: number
    q50_rmse: number
    q50_mape: number
    interval_coverage: number
    interval_width: number
  }>
}

export async function getForecastMetrics(segment: ForecastMetrics['modelSegment'], signal?: AbortSignal): Promise<ForecastMetrics> {
  const payload = await getJson<ApiForecastMetrics>(`/api/v1/forecasts/metrics?segment=${segment}`, signal)
  if (typeof payload !== 'object' || payload === null || !Array.isArray(payload.metrics) || payload.metrics.length !== 2) {
    throw new ForecastApiError('invalid_response', 'Historical evaluation metrics response was not recognized.')
  }
  return {
    modelIdentifier: payload.model_identifier,
    modelSegment: payload.model_segment,
    evaluationSplit: payload.evaluation_split,
    evaluationStartDate: payload.evaluation_start_date,
    evaluationEndDate: payload.evaluation_end_date,
    sourceArtifact: payload.source_artifact,
    dataClassification: payload.data_classification,
    rateUnit: payload.rate_unit,
    metrics: payload.metrics.map((item) => ({
      horizonDays: item.horizon_days,
      rows: item.rows,
      q10Pinball: item.q10_pinball,
      q50Pinball: item.q50_pinball,
      q90Pinball: item.q90_pinball,
      mae: item.q50_mae,
      rmse: item.q50_rmse,
      mape: item.q50_mape,
      intervalCoverage: item.interval_coverage,
      intervalWidth: item.interval_width,
    })),
  }
}

export async function getForecastCapabilities(signal?: AbortSignal): Promise<ForecastCapabilities> {
  const payload = await getJson<ApiForecastCapabilities>('/api/v1/forecasts/capabilities', signal)
  if (!isCapabilities(payload)) throw new ForecastApiError('invalid_response', 'Forecast capabilities response was not recognized.')
  return {
    forecastServiceAvailable: payload.forecast_service_available,
    supportedScenarios: payload.supported_scenarios.map((scenario) => ({
      routeId: scenario.route_id,
      vesselClass: scenario.vessel_class,
      commodity: scenario.commodity,
    })),
    supportedHorizons: payload.supported_horizons,
    earliestObservationDate: payload.earliest_observation_date,
    latestObservationDate: payload.latest_observation_date,
    modelIdentifier: payload.model_identifier,
    modelSha256: payload.model_sha256,
    calibrationSha256: payload.calibration_sha256,
    featureContractSha256: payload.feature_contract_sha256,
    dataSourceClassification: payload.data_source_classification,
    observationSource: payload.observation_source,
  }
}

export async function requestForecast(selection: ForecastSelection, signal?: AbortSignal, idempotencyKey: string = crypto.randomUUID()): Promise<ForecastResult> {
  const payload = await getJson<ApiForecastResult>('/api/v1/forecasts', signal, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify({
      route_id: selection.routeId,
      vessel_class: selection.vesselClass,
      commodity: selection.commodity,
      as_of_date: selection.originDate,
      horizon_days: selection.horizonDays,
    }),
  })
  if (!isForecastResult(payload)) throw new ForecastApiError('invalid_response', 'Forecast response was not recognized.')
  const q10 = finiteNumber(payload.q10_calibrated)
  const q50 = finiteNumber(payload.q50)
  const q90 = finiteNumber(payload.q90_calibrated)
  const q10Raw = finiteNumber(payload.q10_raw)
  const q50Raw = finiteNumber(payload.q50_raw)
  const q90Raw = finiteNumber(payload.q90_raw)
  if ([q10, q50, q90, q10Raw, q50Raw, q90Raw].some((value) => value === null) || q10! > q50! || q50! > q90!) {
    throw new ForecastApiError('invalid_response', 'Forecast response contained invalid or unordered quantiles.')
  }
  return {
    requestId: payload.request_id,
    idempotencyKey: payload.idempotency_key ?? idempotencyKey,
    persistenceStatus: payload.persistence_status ?? 'unsaved',
    persistenceError: payload.persistence_error ?? null,
    routeId: payload.route_id,
    vesselClass: payload.vessel_class,
    commodity: payload.commodity,
    originDate: payload.as_of_date,
    targetDate: payload.target_date,
    horizonDays: payload.horizon_days,
    q10: q10!,
    q50: q50!,
    q90: q90!,
    q10Raw: q10Raw!,
    q50Raw: q50Raw!,
    q90Raw: q90Raw!,
    rateUnit: payload.rate_unit,
    currency: payload.currency,
    modelVersion: payload.model_identifier,
    modelSha256: payload.model_sha256,
    calibrationProvenance: payload.calibration_provenance,
    calibrationSha256: payload.calibration_sha256,
    featureContractSha256: payload.feature_contract_sha256,
    observationSource: payload.observation_source,
    generatedAt: payload.generated_at,
    dataClassification: payload.data_classification,
    validationStatus: payload.validation_status,
    latestObservationDate: payload.latest_observation_date,
  }
}

export async function getForecastRuns(filters: ForecastRunFilters, limit: number, offset: number, signal?: AbortSignal): Promise<ForecastRunPage> {
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  for (const [key, value] of Object.entries({
    route_id: filters.routeId, vessel_class: filters.vesselClass, commodity: filters.commodity,
    horizon_days: filters.horizonDays, origin_date: filters.originDate,
    generated_from: filters.generatedFrom, generated_to: filters.generatedTo,
  })) if (value !== undefined && value !== '') query.set(key, String(value))
  const payload = await getJson<ApiForecastRuns>(`/api/v1/forecasts/runs?${query}`, signal)
  if (!payload || !Array.isArray(payload.items) || !Number.isInteger(payload.total) || !Number.isInteger(payload.limit) || !Number.isInteger(payload.offset)) {
    throw new ForecastApiError('invalid_response', 'Saved forecast history response was not recognized.')
  }
  return { items: payload.items.map(mapForecastResult), total: payload.total, limit: payload.limit, offset: payload.offset }
}

export async function getAllForecastRuns(filters: ForecastRunFilters, signal?: AbortSignal): Promise<ForecastResult[]> {
  const pageSize = 100
  const safeMaximum = 1000
  const first = await getForecastRuns(filters, pageSize, 0, signal)
  if (first.total > safeMaximum) throw new ForecastApiError('export_limit_exceeded', `Export is limited to ${safeMaximum.toLocaleString()} saved forecasts. Refine the filters.`)
  const pages = await Promise.all(Array.from({ length: Math.ceil(first.total / pageSize) - 1 }, (_, index) => getForecastRuns(filters, pageSize, (index + 1) * pageSize, signal)))
  return [...first.items, ...pages.flatMap((page) => page.items)]
}

export async function getHistoricalSeries(selection: ForecastSelection, startDate: string, endDate: string, source: HistoricalSource, signal?: AbortSignal): Promise<HistoricalSeries> {
  const query = new URLSearchParams({
    route_id: selection.routeId,
    vessel_class: selection.vesselClass,
    commodity: selection.commodity,
    start_date: startDate,
    end_date: endDate,
    source,
  })
  const payload = await getJson<ApiHistoricalSeries>(`/api/v1/forecasts/history?${query.toString()}`, signal)
  if (!isHistoricalSeries(payload)) throw new ForecastApiError('invalid_response', 'Historical observations response was not recognized.')
  return {
    routeId: payload.route_id,
    vesselClass: payload.vessel_class,
    commodity: payload.commodity,
    requestedStartDate: payload.requested_start_date,
    requestedEndDate: payload.requested_end_date,
    availableStartDate: payload.available_start_date,
    availableEndDate: payload.available_end_date,
    observationCount: payload.observation_count,
    observations: payload.observations.map((point) => ({
      assessmentDate: point.assessment_date,
      freightRate: point.freight_rate,
      currency: point.currency,
      rateUnit: point.rate_unit,
      sourceIdentity: point.source_identity,
      dataClassification: point.data_classification,
    })),
    assessmentDate: payload.assessment_date,
    currency: payload.currency,
    rateUnit: payload.rate_unit,
    source: payload.source,
    sourceIdentity: payload.source_identity,
    dataClassification: payload.data_classification,
    indexClassification: payload.index_classification,
    latestAvailableObservationDate: payload.latest_available_observation_date,
    assessedAt: payload.assessed_at,
    freshness: payload.freshness,
  }
}

async function getJson<T>(path: string, signal?: AbortSignal, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController()
  let timedOut = false
  const timeout = window.setTimeout(() => { timedOut = true; controller.abort() }, timeoutMs)
  const abort = () => controller.abort()
  signal?.addEventListener('abort', abort, { once: true })
  try {
    const response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...init.headers },
      signal: controller.signal,
    })
    const body: unknown = await response.json().catch(() => null)
    if (!response.ok) {
      const error = isApiError(body) ? body.error : undefined
      throw new ForecastApiError(error?.code ?? 'request_failed', error?.message ?? `Forecast API request failed (${response.status}).`)
    }
    return body as T
  } catch (error) {
    if (error instanceof ForecastApiError) throw error
    if (timedOut) throw new ForecastApiError('request_timeout', 'The forecast service took too long to respond. Retry the request.')
    if (controller.signal.aborted) throw new ForecastApiError('request_cancelled', 'Forecast request was cancelled.')
    throw new ForecastApiError('api_unavailable', 'Unable to reach the forecast service. Check the backend and retry.')
  } finally {
    window.clearTimeout(timeout)
    signal?.removeEventListener('abort', abort)
  }
}

function isApiError(value: unknown): value is { error: { code: string; message: string } } {
  if (typeof value !== 'object' || value === null) return false
  const error = (value as { error?: unknown }).error
  return typeof error === 'object' && error !== null
    && typeof (error as { code?: unknown }).code === 'string'
    && typeof (error as { message?: unknown }).message === 'string'
}

function isCapabilities(value: unknown): value is ApiForecastCapabilities {
  if (typeof value !== 'object' || value === null) return false
  const data = value as Partial<ApiForecastCapabilities>
  return typeof data.forecast_service_available === 'boolean'
    && Array.isArray(data.supported_scenarios)
    && data.supported_scenarios.every((scenario) => typeof scenario === 'object' && scenario !== null
      && typeof scenario.route_id === 'string' && typeof scenario.vessel_class === 'string' && typeof scenario.commodity === 'string')
    && data.supported_horizons?.length === 2
    && typeof data.earliest_observation_date === 'string'
    && typeof data.latest_observation_date === 'string'
    && typeof data.model_identifier === 'string'
    && typeof data.model_sha256 === 'string'
    && typeof data.feature_contract_sha256 === 'string'
    && typeof data.data_source_classification === 'string'
    && typeof data.observation_source === 'string'
}

function isForecastResult(value: unknown): value is ApiForecastResult {
  if (typeof value !== 'object' || value === null) return false
  const data = value as Partial<ApiForecastResult>
  return typeof data.request_id === 'string'
    && typeof data.route_id === 'string'
    && typeof data.vessel_class === 'string'
    && typeof data.commodity === 'string'
    && typeof data.as_of_date === 'string'
    && typeof data.target_date === 'string'
    && typeof data.horizon_days === 'number'
    && typeof data.model_identifier === 'string'
    && typeof data.model_sha256 === 'string'
    && typeof data.calibration_provenance === 'string'
    && typeof data.feature_contract_sha256 === 'string'
    && typeof data.observation_source === 'string'
    && typeof data.latest_observation_date === 'string'
    && typeof data.data_classification === 'string'
    && typeof data.validation_status === 'string'
    && typeof data.generated_at === 'string'
    && typeof data.rate_unit === 'string'
    && typeof data.currency === 'string'
    && [data.q10_raw, data.q50_raw, data.q90_raw, data.q10_calibrated, data.q50, data.q90_calibrated]
      .every((value) => typeof value === 'number' || typeof value === 'string')
}

function mapForecastResult(payload: ApiForecastResult): ForecastResult {
  const q10 = finiteNumber(payload.q10_calibrated)!
  const q50 = finiteNumber(payload.q50)!
  const q90 = finiteNumber(payload.q90_calibrated)!
  return {
    requestId: payload.request_id,
    idempotencyKey: payload.idempotency_key ?? null,
    persistenceStatus: payload.persistence_status ?? 'unsaved',
    persistenceError: payload.persistence_error ?? null,
    routeId: payload.route_id, vesselClass: payload.vessel_class, commodity: payload.commodity,
    originDate: payload.as_of_date, targetDate: payload.target_date, horizonDays: payload.horizon_days,
    q10, q50, q90,
    q10Raw: finiteNumber(payload.q10_raw)!, q50Raw: finiteNumber(payload.q50_raw)!, q90Raw: finiteNumber(payload.q90_raw)!,
    rateUnit: payload.rate_unit, currency: payload.currency, modelVersion: payload.model_identifier,
    modelSha256: payload.model_sha256, calibrationProvenance: payload.calibration_provenance,
    calibrationSha256: payload.calibration_sha256, featureContractSha256: payload.feature_contract_sha256,
    observationSource: payload.observation_source, generatedAt: payload.generated_at,
    dataClassification: payload.data_classification, validationStatus: payload.validation_status,
    latestObservationDate: payload.latest_observation_date,
  }
}

function isHistoricalSeries(value: unknown): value is ApiHistoricalSeries {
  if (typeof value !== 'object' || value === null) return false
  const data = value as Partial<ApiHistoricalSeries>
  return typeof data.route_id === 'string'
    && typeof data.vessel_class === 'string'
    && typeof data.commodity === 'string'
    && typeof data.requested_start_date === 'string'
    && typeof data.requested_end_date === 'string'
    && typeof data.available_start_date === 'string'
    && typeof data.available_end_date === 'string'
    && typeof data.observation_count === 'number'
    && Array.isArray(data.observations)
    && data.observations.every((point) => typeof point.assessment_date === 'string' && Number.isFinite(point.freight_rate)
      && typeof point.source_identity === 'string' && typeof point.data_classification === 'string')
    && typeof data.assessment_date === 'string'
    && typeof data.currency === 'string'
    && typeof data.rate_unit === 'string'
    && (data.source === 'research_csv' || data.source === 'database')
    && Array.isArray(data.source_identity)
    && typeof data.data_classification === 'string'
    && typeof data.index_classification === 'string'
    && typeof data.latest_available_observation_date === 'string'
    && typeof data.assessed_at === 'string'
    && typeof data.freshness === 'string'
}

function finiteNumber(value: number | string): number | null {
  if (typeof value === 'string' && value.trim() === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}
