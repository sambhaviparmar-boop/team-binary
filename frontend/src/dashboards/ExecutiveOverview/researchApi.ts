import { OverviewApiError } from './overviewApi'
import type { HistoricalSource } from './overviewApi'

export type OverviewSource = HistoricalSource | 'rolling_research'
export interface ResearchScenario { route_id: string; vessel_class: string; commodity: string; origin_port: string; destination_port: string }
export interface ResearchForecast extends ResearchScenario {
  forecast_id: string; forecast_origin: string; observation_cutoff: string; target_date: string; horizon_days: number;
  q10: string; q50: string; q90: string; available_at: string; generated_at_utc: string; eligibility_cutoff: string;
  current_planning_eligible: boolean; model_version: string; model_checksum: string; manifest_sha256: string; projection_verified: boolean;
}
export interface ResearchPayload {
  source: 'rolling_research'; classification: 'RESEARCH_ONLY_UNAPPROVED_SIMULATION'; operational_ready: false; rate_unit: 'USD/DMT';
  status: 'ready' | 'empty' | 'unavailable'; integrity: 'verified' | 'failed' | 'unavailable'; read_at_utc: string; decision_cutoff: string;
  revision: string | null; manifest_sha256: string | null; stale: boolean; latest_observation_date: string | null; latest_freight_rate: number | null;
  coverage: { start: string | null; end: string | null; observation_count: number; selected_observation_count: number; supported_series_count: number; route_count: number };
  scenarios: ResearchScenario[]; selected_scenarios: ResearchScenario[];
  trend: { date: string; average_rate: number; observation_count: number }[]; forecasts: ResearchForecast[];
  forecast_status: string; warnings: string[];
  pipeline: { checked_at: string | null; state: string; database_connectivity: string; last_successful_synchronization: string | null;
    latest_synchronized_observation_date: string | null; latest_publication_origin: string | null; latest_publication_available_at: string | null;
    latest_successful_publication_run: string | null; missed_publication_days: number | null;
    schedulers: { name: string; configured_local_time: string; timezone: string; status: 'running' | 'not_running' | 'unknown'; checked_at: string | null; next_execution: string | null }[];
  };
}
export interface ResearchFilters { route: string; vessel: string; commodity: string; cutoff: string }
export const allResearchFilters: ResearchFilters = { route: 'all', vessel: 'all', commodity: 'all', cutoff: '' }

function object(value: unknown): value is Record<string, unknown> { return value !== null && typeof value === 'object' }
function nullableString(value: unknown) { return value === null || typeof value === 'string' }
function timestamp(value: unknown) { return typeof value === 'string' && Number.isFinite(Date.parse(value)) }
function integer(value: unknown) { return Number.isSafeInteger(value) && (value as number) >= 0 }
function scenario(value: unknown): value is ResearchScenario { return object(value) && ['route_id', 'vessel_class', 'commodity', 'origin_port', 'destination_port'].every(key => typeof value[key] === 'string') }
function forecast(value: unknown): value is ResearchForecast {
  if (!object(value) || !scenario(value)) return false
  const row = value as unknown as Record<string, unknown>
  const rates = ['q10', 'q50', 'q90'].map(key => typeof row[key] === 'string' ? Number(row[key]) : NaN)
  return rates.every(rate => Number.isFinite(rate) && rate > 0) && rates[0] <= rates[1] && rates[1] <= rates[2] &&
    ['forecast_id', 'forecast_origin', 'observation_cutoff', 'target_date', 'model_version', 'model_checksum', 'manifest_sha256'].every(key => typeof row[key] === 'string') &&
    ['available_at', 'generated_at_utc', 'eligibility_cutoff'].every(key => timestamp(row[key])) && [30, 60].includes(Number(row.horizon_days)) &&
    typeof row.current_planning_eligible === 'boolean' && row.projection_verified === true &&
    Date.parse(String(row.generated_at_utc)) <= Date.parse(String(row.available_at)) && Date.parse(String(row.available_at)) <= Date.parse(String(row.eligibility_cutoff))
}
export function isResearchPayload(value: unknown): value is ResearchPayload {
  if (!object(value) || value.source !== 'rolling_research' || value.classification !== 'RESEARCH_ONLY_UNAPPROVED_SIMULATION' || value.operational_ready !== false || value.rate_unit !== 'USD/DMT') return false
  if (!['ready', 'empty', 'unavailable'].includes(String(value.status)) || !['verified', 'failed', 'unavailable'].includes(String(value.integrity)) || !timestamp(value.read_at_utc) || !timestamp(value.decision_cutoff) || typeof value.stale !== 'boolean') return false
  if (!nullableString(value.latest_observation_date) || !nullableString(value.revision) || !nullableString(value.manifest_sha256) || !(value.latest_freight_rate === null || typeof value.latest_freight_rate === 'number' && Number.isFinite(value.latest_freight_rate) && value.latest_freight_rate > 0)) return false
  if (!object(value.coverage) || !['observation_count', 'selected_observation_count', 'supported_series_count', 'route_count'].every(key => integer((value.coverage as Record<string, unknown>)[key])) || !nullableString(value.coverage.start) || !nullableString(value.coverage.end)) return false
  if (!Array.isArray(value.scenarios) || !value.scenarios.every(scenario) || !Array.isArray(value.selected_scenarios) || !value.selected_scenarios.every(scenario)) return false
  if (!Array.isArray(value.trend) || !value.trend.every(row => object(row) && typeof row.date === 'string' && typeof row.average_rate === 'number' && Number.isFinite(row.average_rate) && row.average_rate > 0 && integer(row.observation_count))) return false
  if (!Array.isArray(value.forecasts) || !value.forecasts.every(forecast) || typeof value.forecast_status !== 'string' || !Array.isArray(value.warnings) || !value.warnings.every(row => typeof row === 'string')) return false
  const cutoff = Date.parse(String(value.decision_cutoff))
  const localDay = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(cutoff))
  if (value.latest_observation_date !== null && String(value.latest_observation_date) >= localDay) return false
  if (value.trend.some(row => String(row.date) >= localDay)) return false
  if (value.forecasts.some(row => Date.parse(row.eligibility_cutoff) > cutoff || row.forecast_origin > localDay || row.current_planning_eligible !== (row.forecast_origin === localDay))) return false
  const pipeline = value.pipeline
  return object(pipeline) && typeof pipeline.state === 'string' && typeof pipeline.database_connectivity === 'string' &&
    ['checked_at', 'last_successful_synchronization', 'latest_synchronized_observation_date', 'latest_publication_origin', 'latest_publication_available_at', 'latest_successful_publication_run'].every(key => nullableString(pipeline[key])) &&
    (pipeline.missed_publication_days === null || integer(pipeline.missed_publication_days)) && Array.isArray(pipeline.schedulers) &&
    pipeline.schedulers.every(row => object(row) && typeof row.name === 'string' && typeof row.configured_local_time === 'string' && typeof row.timezone === 'string' && ['running', 'not_running', 'unknown'].includes(String(row.status)) && nullableString(row.checked_at) && nullableString(row.next_execution))
}
export async function loadResearch(filters: ResearchFilters, signal: AbortSignal) {
  const query = new URLSearchParams()
  if (filters.route !== 'all') query.set('route_id', filters.route)
  if (filters.vessel !== 'all') query.set('vessel_class', filters.vessel)
  if (filters.commodity !== 'all') query.set('commodity', filters.commodity)
  if (filters.cutoff) query.set('decision_cutoff', filters.cutoff)
  const response = await fetch(`/api/v1/dashboard/overview/research?${query}`, { signal, cache: 'no-store' })
  let body: unknown
  try { body = await response.json() } catch { throw new OverviewApiError('INVALID_RESPONSE', 'The research API returned an unreadable response.') }
  if (!response.ok) {
    const detail = object(body) && object(body.detail) ? body.detail : null
    throw new OverviewApiError(typeof detail?.code === 'string' ? detail.code : `HTTP_${response.status}`, typeof detail?.message === 'string' ? detail.message : 'The research request was rejected. Check the decision cutoff and scenario.')
  }
  if (!isResearchPayload(body)) throw new OverviewApiError('INVALID_RESPONSE', 'Research provenance or values failed the API contract. No values were displayed.')
  return body
}
