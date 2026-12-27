import type { Cohort } from './analytics'

export type HistoricalSource = 'postgresql' | 'research_csv'
export type ForecastHorizon = 30 | 60
export interface ForecastRequestParams {
  source: HistoricalSource; horizon: ForecastHorizon; origin: string; route: string; vessel: string; commodity: string
}
export interface ScenarioForecast extends HistoricalScenario {
  forecast_id: string; horizon_days: ForecastHorizon; forecast_origin: string; observation_cutoff: string; target_date: string
  q10: number; q50: number; q90: number; raw_quantile_crossing: boolean; rate_unit: 'USD/DMT'
}
export interface EvaluationMetric {
  status: 'verified' | 'unavailable'; period: string | null; calibration_method: string | null
  segment: string | null; segment_value: string | null; horizon_days: ForecastHorizon | null
  sample_count: number | null; q50_mape_pct: number | null; empirical_coverage_pct: number | null
  interval_width_usd_dmt: number | null; mape_definition: string | null; scope_note: string
}
export interface ForecastProvenance {
  source: HistoricalSource; mode: 'on_demand_historical_inference'; classification: 'HISTORICAL_SYNTHETIC_BENCHMARK'
  rate_unit: 'USD/DMT'; operational_ready: false; read_at_utc: string
  model_version: string; model_checksum: string; calibration_checksum: string; input_snapshot_checksum: string
  stale: boolean; historical_age_days: number; warnings: string[]
}
export interface ForecastOverviewResponse {
  provenance: ForecastProvenance; forecast_origin: string | null; observation_cutoff: string | null; target_date: string | null
  forecasts: ScenarioForecast[]; evaluation: EvaluationMetric; status: 'ready' | 'empty' | 'unavailable'
}
export interface HistoricalFilters { start: string; end: string; route: string; vessel: string; commodity: string }
export const allHistoricalFilters: HistoricalFilters = { start: '', end: '', route: 'all', vessel: 'all', commodity: 'all' }
export interface HistoricalScenario { route_id: string; origin_port: string; destination_port: string; vessel_class: string; commodity: string }
export interface HistoricalProvenance {
  source: HistoricalSource; classification: 'HISTORICAL_SYNTHETIC_BENCHMARK'; rate_unit: 'USD/DMT';
  operational_ready: false; read_at_utc: string; dataset_revision: string;
  dataset_observation_count: number; dataset_series_count: number;
  coverage_start: string; coverage_end: string; benchmark_matches_documented: boolean;
  historical_age_days: number; stale: boolean; stale_after_days: number; warnings: string[];
}
export interface HistoricalKpis {
  average_freight_rate: number | null; historical_observation_count: number;
  distinct_route_count: number; supported_series_count: number;
  vessel_classes: string[]; commodities: string[];
  earliest_observation_date: string | null; latest_observation_date: string | null;
}
export interface OverviewPayload {
  provenance: HistoricalProvenance; kpis: HistoricalKpis; selected_scenarios: HistoricalScenario[];
  status: 'ready' | 'empty'; forecasting_status: 'not_integrated'; optimization_status: 'not_integrated';
}
export interface HistoricalFilterOptions {
  provenance: HistoricalProvenance; scenarios: HistoricalScenario[];
  routes: { route_id: string; origin_port: string; destination_port: string }[];
  vessel_classes: string[]; commodities: string[];
}
export interface HistoricalTrends {
  cohorts: Cohort[];
  provenance: HistoricalProvenance; points: { date: string; average_freight_rate: number; observation_count: number; bdi_proxy?: number | null; bpi_proxy?: number | null }[];
  aggregation: 'arithmetic_mean_of_observations'; status: 'ready' | 'empty';
}
export interface HistoricalBundle { overview: OverviewPayload; options: HistoricalFilterOptions; trends: HistoricalTrends }

export class OverviewApiError extends Error {
  code: string
  constructor(code: string, message: string) { super(message); this.code = code }
}

export function buildOverviewQuery(source: HistoricalSource, filters: HistoricalFilters) {
  const query = new URLSearchParams({ source, granularity: 'day' })
  if (filters.start) query.set('start_date', filters.start)
  if (filters.end) query.set('end_date', filters.end)
  if (filters.route !== 'all') query.set('route_id', filters.route)
  if (filters.vessel !== 'all') query.set('vessel_class', filters.vessel)
  if (filters.commodity !== 'all') query.set('commodity', filters.commodity)
  return query.toString()
}

function object(value: unknown): value is Record<string, unknown> { return value !== null && typeof value === 'object' }
function strings(value: unknown): value is string[] { return Array.isArray(value) && value.every(item => typeof item === 'string') }
function count(value: unknown) { return Number.isSafeInteger(value) && (value as number) >= 0 }
function provenance(value: unknown): value is HistoricalProvenance {
  return object(value) && ['postgresql', 'research_csv'].includes(String(value.source)) &&
    value.classification === 'HISTORICAL_SYNTHETIC_BENCHMARK' && value.rate_unit === 'USD/DMT' && value.operational_ready === false &&
    typeof value.dataset_revision === 'string' && /^[a-f0-9]{64}$/.test(value.dataset_revision) &&
    typeof value.read_at_utc === 'string' && Number.isFinite(Date.parse(value.read_at_utc)) &&
    typeof value.coverage_start === 'string' && typeof value.coverage_end === 'string' &&
    typeof value.stale === 'boolean' && typeof value.benchmark_matches_documented === 'boolean' &&
    count(value.historical_age_days) && count(value.dataset_observation_count) && count(value.dataset_series_count) && strings(value.warnings)
}
function scenarios(value: unknown): value is HistoricalScenario[] {
  return Array.isArray(value) && value.every(row => object(row) && ['route_id', 'origin_port', 'destination_port', 'vessel_class', 'commodity'].every(key => typeof row[key] === 'string'))
}
function overview(value: unknown): value is OverviewPayload {
  if (!object(value) || !provenance(value.provenance) || !object(value.kpis) || !scenarios(value.selected_scenarios)) return false
  const kpis = value.kpis
  return ['ready', 'empty'].includes(String(value.status)) && value.forecasting_status === 'not_integrated' && value.optimization_status === 'not_integrated' &&
    (kpis.average_freight_rate === null || (typeof kpis.average_freight_rate === 'number' && Number.isFinite(kpis.average_freight_rate) && kpis.average_freight_rate > 0)) &&
    ['historical_observation_count', 'distinct_route_count', 'supported_series_count'].every(key => count(kpis[key])) && strings(kpis.vessel_classes) && strings(kpis.commodities) &&
    (kpis.latest_observation_date === null || typeof kpis.latest_observation_date === 'string') && (kpis.earliest_observation_date === null || typeof kpis.earliest_observation_date === 'string')
}
function options(value: unknown): value is HistoricalFilterOptions {
  return object(value) && provenance(value.provenance) && scenarios(value.scenarios) && Array.isArray(value.routes) &&
    value.routes.every(row => object(row) && ['route_id', 'origin_port', 'destination_port'].every(key => typeof row[key] === 'string')) && strings(value.vessel_classes) && strings(value.commodities)
}
function trends(value: unknown): value is HistoricalTrends {
  return object(value) && provenance(value.provenance) && value.aggregation === 'arithmetic_mean_of_observations' && ['ready', 'empty'].includes(String(value.status)) &&
    Array.isArray(value.cohorts) && scenarios(value.cohorts) && value.cohorts.every(item => {
      const row = item as unknown as Record<string, unknown>
      return [row.minimum, row.maximum, row.average_rate].every(v => typeof v === 'number' && Number.isFinite(v) && v > 0) &&
        (row.cargo_tonnes === null || (typeof row.cargo_tonnes === 'number' && Number.isFinite(row.cargo_tonnes) && row.cargo_tonnes > 0)) &&
        typeof row.start === 'string' && typeof row.end === 'string' && typeof row.dates_key === 'string' && count(row.observation_count)
    }) && Array.isArray(value.points) && value.points.every(row => object(row) && typeof row.date === 'string' && typeof row.average_freight_rate === 'number' && Number.isFinite(row.average_freight_rate) && row.average_freight_rate > 0 && [row.bdi_proxy, row.bpi_proxy].every(v => v == null || (typeof v === "number" && Number.isFinite(v) && v > 0)) && count(row.observation_count) && Number(row.observation_count) > 0)
}
async function read<T>(url: string, valid: (value: unknown) => value is T, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal, cache: 'no-store' })
  let body: unknown
  try { body = await response.json() } catch { throw new OverviewApiError('INVALID_RESPONSE', 'The historical API returned an unreadable response.') }
  if (!response.ok) {
    const detail = object(body) && object(body.detail) ? body.detail : null
    throw new OverviewApiError(typeof detail?.code === 'string' ? detail.code : `HTTP_${response.status}`,
      typeof detail?.message === 'string' ? detail.message : 'The historical request failed. Check the filters and source connection.')
  }
  if (!valid(body)) throw new OverviewApiError('INVALID_RESPONSE', 'Historical API data did not match the expected contract. No values were displayed.')
  return body
}
export async function loadHistoricalOverview(source: HistoricalSource, filters: HistoricalFilters, signal: AbortSignal): Promise<HistoricalBundle> {
  const query = buildOverviewQuery(source, filters)
  const root = '/api/v1/dashboard/overview'
  const [data, registry, series] = await Promise.all([
    read(`${root}?${query}`, overview, signal),
    read(`${root}/filters?${query}`, options, signal),
    read(`${root}/trends?${query}`, trends, signal),
  ])
  if ([data.provenance, registry.provenance, series.provenance].some(item => item.source !== source || item.dataset_revision !== data.provenance.dataset_revision)) {
    throw new OverviewApiError('SNAPSHOT_CHANGED', 'The historical snapshot changed between requests. Refresh before reviewing these values.')
  }
  return { overview: data, options: registry, trends: series }
}

function isIsoDate(value: unknown): value is string {
  return typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value
}

function isScenarioForecast(value: unknown): value is ScenarioForecast {
  if (!object(value) || !scenarios([value])) return false
  const row = value as Record<string, unknown>
  const q10 = row.q10, q50 = row.q50, q90 = row.q90
  return typeof row.forecast_id === 'string' && row.forecast_id.length > 0 &&
    (row.horizon_days === 30 || row.horizon_days === 60) &&
    isIsoDate(row.forecast_origin) && isIsoDate(row.observation_cutoff) && isIsoDate(row.target_date) &&
    Date.parse(row.forecast_origin) - Date.parse(row.observation_cutoff) === 86400000 &&
    Date.parse(row.target_date) - Date.parse(row.forecast_origin) === Number(row.horizon_days) * 86400000 &&
    typeof q10 === 'number' && typeof q50 === 'number' && typeof q90 === 'number' &&
    [q10, q50, q90].every(v => Number.isFinite(v) && v > 0) && q10 <= q50 && q50 <= q90 &&
    typeof row.raw_quantile_crossing === 'boolean' && row.rate_unit === 'USD/DMT'
}

export function isForecastPayload(value: unknown): value is ForecastOverviewResponse {
  if (!object(value) || !object(value.provenance) || !object(value.evaluation)) return false
  const p = value.provenance as Record<string, unknown>
  if (!['postgresql', 'research_csv'].includes(String(p.source)) || p.mode !== 'on_demand_historical_inference' ||
      p.classification !== 'HISTORICAL_SYNTHETIC_BENCHMARK' || p.rate_unit !== 'USD/DMT' || p.operational_ready !== false ||
      typeof p.read_at_utc !== 'string' || !Number.isFinite(Date.parse(p.read_at_utc)) ||
      typeof p.model_version !== 'string' || typeof p.model_checksum !== 'string' ||
      typeof p.calibration_checksum !== 'string' || typeof p.input_snapshot_checksum !== 'string' ||
      typeof p.stale !== 'boolean' || !count(p.historical_age_days) ||
      !Array.isArray(p.warnings) || !p.warnings.every(w => typeof w === 'string')) return false
  if (!['ready', 'empty', 'unavailable'].includes(String(value.status))) return false
  if (!Array.isArray(value.forecasts) || !value.forecasts.every(isScenarioForecast)) return false
  if (!isIsoDate(value.forecast_origin) || !isIsoDate(value.observation_cutoff) || !isIsoDate(value.target_date) ||
    value.forecasts.some(row => row.forecast_origin !== value.forecast_origin || row.observation_cutoff !== value.observation_cutoff || row.target_date !== value.target_date)) return false
  const ev = value.evaluation as Record<string, unknown>
  if (!['verified', 'unavailable'].includes(String(ev.status)) || typeof ev.scope_note !== 'string') return false
  if (ev.status === 'verified') {
    if (typeof ev.q50_mape_pct !== 'number' || !Number.isFinite(ev.q50_mape_pct) ||
        typeof ev.empirical_coverage_pct !== 'number' || !Number.isFinite(ev.empirical_coverage_pct) ||
        !count(ev.sample_count) || Number(ev.sample_count) <= 0) return false
  }
  return true
}

export async function loadHistoricalForecast(params: ForecastRequestParams, signal: AbortSignal): Promise<ForecastOverviewResponse> {
  const query = new URLSearchParams({ source: params.source, horizon_days: String(params.horizon) })
  if (params.origin) query.set('origin', params.origin)
  if (params.route !== 'all') query.set('route_id', params.route)
  if (params.vessel !== 'all') query.set('vessel_class', params.vessel)
  if (params.commodity !== 'all') query.set('commodity', params.commodity)
  const payload = await read(`/api/v1/dashboard/overview/forecasts?${query}`, isForecastPayload, signal)
  if (payload.provenance.source !== params.source) {
    throw new OverviewApiError('SOURCE_MISMATCH', 'Forecast response returned an unexpected data source.')
  }
  if (!isIsoDate(payload.forecast_origin) || !isIsoDate(payload.target_date) || !isIsoDate(payload.observation_cutoff) ||
      (params.origin && payload.forecast_origin !== params.origin) ||
      Date.parse(payload.target_date) - Date.parse(payload.forecast_origin) !== params.horizon * 86400000 ||
      Date.parse(payload.forecast_origin) - Date.parse(payload.observation_cutoff) !== 86400000 ||
      payload.forecasts.some(row => row.horizon_days !== params.horizon ||
        (params.route !== 'all' && row.route_id !== params.route) ||
        (params.vessel !== 'all' && row.vessel_class !== params.vessel) ||
        (params.commodity !== 'all' && row.commodity !== params.commodity))) {
    throw new OverviewApiError('REQUEST_MISMATCH', 'Forecast response does not match the requested dates, horizon or scenario.')
  }
  signal.throwIfAborted()
  return payload
}
