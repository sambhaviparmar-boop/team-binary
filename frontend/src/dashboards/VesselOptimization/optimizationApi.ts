const backendUrl = (import.meta.env.VITE_BACKEND_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

export const modeLabels = {
  deterministic: 'Deterministic Direct Optimization',
  transportation: 'Deterministic Transportation Optimization',
  stochastic: 'Stochastic Optimization',
}
export type Mode = keyof typeof modeLabels
export type Commodity = 'coking_coal' | 'thermal_coal'
export type BookingOffset = 0 | 30 | 60

export interface ScheduleEvidence {
  booking_date?: string
  voyage_start_date?: string
  voyage_hours?: number
  estimated_arrival_date?: string
  berth_entry_date?: string
  estimated_delivery_date?: string
  waiting_days?: number
  demurrage_days?: number
  normal_delivery_date?: string
  latest_delivery_date?: string
  delivery_deadline?: string
  status: string
}

export interface PortOption {
  id: string
  name: string
  classification: string
  requires_tide_window: boolean
  deterministic_available: boolean
  stochastic_available: boolean
  destination_available: boolean
  candidate_vessel_ids: string[]
  reason: string
  berths: { id: string; name: string; commodities: Commodity[] }[]
}

export interface Catalog {
  commodities: { id: Commodity; name: string }[]
  direct_rate_notice: string
  forecast_scenarios: {
    port_id: string
    vessel_id: string
    commodity: Commodity
    booking_available: boolean
  }[]
  ports: PortOption[]
  transportation_examples: TransportationExampleOption[]
  comparison: { comparable: boolean; reason: string }
  booking_fixture: {
    route_id: string
    as_of: string
    screen_date: string
    port_id: string
    vessel_id: string
    commodity: Commodity
    quantity_tonnes: number
    moisture_percent: number
  }
}

export async function loadCatalog(): Promise<Catalog | null> {
  try {
    const response = await fetch(`${backendUrl}/api/v1/vessel-optimization/catalog`, {
      signal: AbortSignal.timeout(10000),
    })
    return response.ok ? await response.json() : null
  } catch {
    return null
  }
}

export type WeightBasis = 'WMT' | 'DMT'

export interface OptimizationRequest {
  request_id: string
  as_of: string
  mode: Mode
  delivery_deadline?: string
  booking_schedule?: {
    booking_offsets: BookingOffset[]
    use_synthetic_haldia_tides?: boolean
  }
  cargo: {
    cargo_request_id: string
    quantity_tonnes: number
    commodity: Commodity
    weight_basis: WeightBasis
    moisture_percent: number
  }
  planning: {
    destination_port_id: string
    vessel_ids: string[]
    transportation_context?: string
    berth_ids?: string[]
  }
}

interface Alternative {
  candidate_id: string
  vessel?: string
  port?: string
  berth?: string | null
  booking_offset?: number | null
  schedule?: ScheduleEvidence
  objective_cost?: number | null
}

export interface BaselineComparison {
  policy: string
  vessel: string | null
  baseline_cost: number | null
  optimized_cost: number | null
  currency: string
  savings: number | null
  savings_percent: number | null
  reason: string | null
  component_differences: { component: string; baseline: number; optimized: number; difference: number }[]
}

export interface Recommendation {
  booking_comparison?: {
    immediate_vessel: string | null
    immediate_cost: number | null
    optimized_vessel: string | null
    optimized_booking_date: string | null
    optimized_cost: number | null
    savings: number | null
    savings_percent: number | null
    reason: string | null
  } | null
  forecast_distributions?: {
    candidate_id?: string
    route_id: string
    vessel_class: string
    commodity: Commodity
    assessment_date: string
    target_date: string
    horizon_days: number
    rate_unit: string
    q10_calibrated: number
    q50: number
    q90_calibrated: number
    used_for_pricing: boolean
  }[]
  baseline_comparisons?: BaselineComparison[]
  solver_status: string
  selected_plan: {
    candidate_id?: string
    vessel_id: string
    vessel_class: string
    port_id: string
    berth_id: string | null
    origin_port_id?: string
    transportation_mode: string
    cargo_quantity_tonnes: number
    cargo_basis: WeightBasis
    booking_offset?: number | null
    schedule?: ScheduleEvidence
    route_id?: string
  } | null
  expected_cost: number | null
  currency: string
  cost_breakdown: {
    cost_code: string
    scope_id?: string
    quantity?: number
    quantity_unit?: string
    unit_rate?: number
    rate_unit?: string
    amount: number
    currency: string
  }[]
  alternatives: Alternative[]
  runner_up: Alternative | null
  rejected_candidates: {
    candidate_id: string
    vessel?: string
    rejection_classification: string
    reasons?: string[] | null
    booking_offset?: number | null
    rejection_type?: string
    schedule?: ScheduleEvidence
  }[]
  constraint_explanations: {
    constraint_id: string
    name: string
    status: string
    actual_value: string | number | null
    allowed_value: string | number | null
    unit: string | null
  }[]
  risk_metrics?: {
    expected_cost?: number | null
    minimum_scenario_cost?: number | null
    maximum_scenario_cost?: number | null
    probability_weighted_standard_deviation?: number | null
  } | null
  scenario_costs?: {
    scenario_id: string
    freight_case?: string | null
    congestion_case?: string | null
    waiting_days?: number | null
    probability_weight?: number | null
    freight_cost?: number | null
    congestion_waiting_cost?: number | null
    demurrage_cost?: number | null
    total_cost?: number | null
  }[]
  oracle_verification: { verified: boolean } | null
  data_provenance: {
    classification: string
    source_reference?: string
    data_status?: string
    effective_from?: string | null
    effective_to?: string | null
    model_sha256?: string
  }[]
  assumptions: string[]
  warnings: string[]
  operational_ready: boolean
}

export async function checkBackend(): Promise<boolean> {
  try {
    const response = await fetch(`${backendUrl}/health`, { signal: AbortSignal.timeout(5000) })
    return response.ok && (await response.json()).status === 'ok'
  } catch {
    return false
  }
}

export interface TransportationExampleOption {
  id: string
  label: string
  quantity_wmt: number
  editable_quantity: boolean
  commodity: Commodity
  vessel_ids?: string[]
  route?: string
}

export interface TideEvidence {
  vessel: string
  window_id: string
  window_start: string
  window_end: string
  arrival_at: string
  deadline: string
  draft_limit_m: number | null
  entry_at: string | null
  waiting_hours: number | null
  status: string
  reasons: string[]
  cost_breakdown: Recommendation['cost_breakdown']
}

export interface TransportationPlan {
  candidate_id: string
  transportation_mode: string
  vessel: string
  port: string
  berth: string | null
  objective_cost: number
  schedule?: ScheduleEvidence
  cost_breakdown: Recommendation['cost_breakdown']
  legs: { id: string; vessel: string; origin: string; destination: string; quantity: number; basis: string; departure_at: string; arrival_at: string }[]
  tide_checks: TideEvidence[]
  transfer?: {
    service_id: string
    mother_vessel: string
    connecting_vessel: string
    intermediate_port?: string
    final_destination?: string
    quantity: number
    retained_wmt?: number
    basis: string
    hours: number
    storage_hours?: number
    transfer_start_at?: string
    transfer_complete_at?: string
    connecting_departure_at?: string
    post_transfer_draft_m?: number
    service_capacity_wmt: number
    throughput_wmt_per_day: number
  }
}

export interface TransportationResult extends Omit<Recommendation, 'selected_plan' | 'alternatives' | 'runner_up' | 'rejected_candidates'> {
  selected_plan: TransportationPlan | null
  alternatives: TransportationPlan[]
  runner_up: TransportationPlan | null
  rejected_candidates: {
    candidate_id: string
    transportation_mode: string
    vessel: string
    rejection_type?: string
    rejection_classification: string
    reasons: string[]
    tide_checks?: TideEvidence[]
  }[]
}


export function runOptimization(input: OptimizationRequest) {
  return postRecommendation<Recommendation | TransportationResult>(input)
}

function objectRows(value: unknown): object[] {
  return Array.isArray(value) ? value.filter(row => row && typeof row === 'object' && !Array.isArray(row)) : []
}

async function postRecommendation<Result>(input: OptimizationRequest) {
  let response: Response
  try {
    response = await fetch(`${backendUrl}/api/v1/vessel-optimization/optimize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(input),
      signal: AbortSignal.timeout(30000),
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      return { type: 'server-error', message: 'The optimization timed out. Try again.' } as const
    }
    return { type: 'connection-error' } as const
  }

  const body = await response.json().catch(() => null)
  if (response.ok && body?.schema_version === 'sprint3-recommendation-v1') {
    if (typeof body.solver_status !== 'string') {
      return { type: 'server-error', message: 'The backend response is missing the optimization status.' } as const
    }
    return {
      type: 'result',
      data: {
        ...body,
        selected_plan: body.selected_plan ?? null,
        expected_cost: body.expected_cost ?? null,
        cost_breakdown: objectRows(body.cost_breakdown),
        alternatives: objectRows(body.alternatives),
        rejected_candidates: objectRows(body.rejected_candidates),
        constraint_explanations: objectRows(body.constraint_explanations),
        forecast_distributions: objectRows(body.forecast_distributions),
        scenario_costs: objectRows(body.scenario_costs),
        baseline_comparisons: objectRows(body.baseline_comparisons),
        warnings: Array.isArray(body.warnings) ? body.warnings.filter((value: unknown) => typeof value === 'string') : [],
      } as Result,
    } as const
  }
  const errors = objectRows(body?.errors) as { field?: string; message?: string }[]
  const messages = errors.flatMap(error => typeof error.message === 'string'
    ? [error.field ? `${error.field}: ${error.message}` : error.message]
    : [])
  if (response.status === 422 && body?.schema_version === 'sprint3-error-v1') {
    return {
      type: 'input-error',
      title: body.status === 'unsupported' ? 'Unsupported input' : 'Invalid input',
      messages: messages.length ? messages : ['The backend rejected this optimization request. Check your inputs and try again.'],
    } as const
  }
  return {
    type: 'server-error',
    message: (body?.schema_version === 'sprint3-error-v1' ? messages[0] : undefined) ?? (response.status === 503
      ? 'The backend is reachable, but the SCIP solver is unavailable.'
      : response.ok ? 'The backend returned an unreadable optimization result. Try again.'
        : 'The backend could not complete or verify this request. Try again.'),
  } as const
}


