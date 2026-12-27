import type { Cohort } from './analytics'

export type HistoricalSource = 'postgresql' | 'research_csv'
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
