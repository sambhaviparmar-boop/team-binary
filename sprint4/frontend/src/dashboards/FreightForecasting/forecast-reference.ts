import type { ForecastScenario, ForecastSelection } from '../../types/forecast-types'

// Read-only reference values from FrozenForecastAdapter(source="research_csv").
// The browser uses this catalog only to prevent unsupported selector combinations.
export const SUPPORTED_SCENARIOS: readonly ForecastScenario[] = [
  { routeId: 'AUS-HYD-HLD', vesselClass: 'Handymax', commodity: 'thermal_coal' },
  { routeId: 'AUS-HYD-HLD', vesselClass: 'Supramax', commodity: 'thermal_coal' },
  { routeId: 'AUS-HYD-PRD', vesselClass: 'Capesize', commodity: 'coking_coal' },
  { routeId: 'AUS-HYD-PRD', vesselClass: 'Capesize', commodity: 'thermal_coal' },
  { routeId: 'AUS-HYD-PRD', vesselClass: 'Panamax', commodity: 'coking_coal' },
  { routeId: 'AUS-HYD-PRD', vesselClass: 'Panamax', commodity: 'thermal_coal' },
  { routeId: 'AUS-HYD-PRD', vesselClass: 'Supramax', commodity: 'thermal_coal' },
  { routeId: 'AUS-HYD-VIZ', vesselClass: 'Capesize', commodity: 'coking_coal' },
  { routeId: 'AUS-HYD-VIZ', vesselClass: 'Capesize', commodity: 'thermal_coal' },
  { routeId: 'AUS-HYD-VIZ', vesselClass: 'Panamax', commodity: 'coking_coal' },
  { routeId: 'AUS-HYD-VIZ', vesselClass: 'Panamax', commodity: 'thermal_coal' },
  { routeId: 'AUS-HYD-VIZ', vesselClass: 'Supramax', commodity: 'thermal_coal' },
]

export const SUPPORTED_HORIZONS = [30, 60] as const
export const FIRST_OBSERVATION_DATE = '2021-01-01'
export const LAST_OBSERVATION_DATE = '2025-12-31'
export const FROZEN_MODEL_VERSION = 'freightiq-capesize-frozen-30-60-v1'
export const FROZEN_MODEL_SHA256 = '8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6'
export const CALIBRATION_SHA256 = '8cb7db85b5031db9b6f68398bb19200e501fd4d50c9d597730a0f7e1565e1538'
export const CALIBRATION_PERIOD = '2024-07-01 to 2024-12-31'

export const INITIAL_SELECTION: ForecastSelection = {
  routeId: 'AUS-HYD-HLD',
  vesselClass: 'Handymax',
  commodity: 'thermal_coal',
  originDate: LAST_OBSERVATION_DATE,
  horizonDays: 30,
}

export function isSupportedScenario(selection: Pick<ForecastSelection, 'routeId' | 'vesselClass' | 'commodity'>): boolean {
  return SUPPORTED_SCENARIOS.some((scenario) => scenario.routeId === selection.routeId
    && scenario.vesselClass === selection.vesselClass && scenario.commodity === selection.commodity)
}

export function validateForecastSelection(selection: ForecastSelection): string[] {
  const errors: string[] = []
  if (!isSupportedScenario(selection)) errors.push('Choose a supported route, vessel class, and commodity combination.')
  if (!SUPPORTED_HORIZONS.some((horizon) => horizon === selection.horizonDays)) errors.push('Choose a supported 30-day or 60-day horizon.')
  if (selection.originDate < FIRST_OBSERVATION_DATE || selection.originDate > LAST_OBSERVATION_DATE) {
    errors.push(`Choose an origin date from ${FIRST_OBSERVATION_DATE} through ${LAST_OBSERVATION_DATE}.`)
  }
  return errors
}
