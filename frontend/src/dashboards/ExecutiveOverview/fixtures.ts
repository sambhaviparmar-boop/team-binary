/** UI preview only. These invented values are not model outputs or repository data. */
export const provenance = {
  classification: 'SYNTHETIC_UI_FIXTURE',
  asOf: '2025-12-31T12:00:00Z',
  version: 'executive-ui-v1',
  unit: 'USD/DMT',
} as const

export const routes = ['Hay Point → Haldia', 'Hay Point → Paradip', 'Hay Point → Visakhapatnam'] as const
export const vessels = ['Handymax', 'Supramax', 'Panamax', 'Capesize'] as const
export const commodities = ['Thermal coal', 'Coking coal'] as const
export interface Observation { date: string; route: string; vessel: string; commodity: string; rate: number }
const series = [
  [0, 'Handymax', 'Thermal coal', 24.4], [0, 'Supramax', 'Thermal coal', 23.2],
  [1, 'Supramax', 'Thermal coal', 22.2], [1, 'Panamax', 'Thermal coal', 20.8],
  [1, 'Panamax', 'Coking coal', 23.1], [1, 'Capesize', 'Thermal coal', 18.5],
  [1, 'Capesize', 'Coking coal', 20.5], [2, 'Supramax', 'Thermal coal', 21.8],
  [2, 'Panamax', 'Thermal coal', 20.2], [2, 'Panamax', 'Coking coal', 22.3],
  [2, 'Capesize', 'Thermal coal', 18.1], [2, 'Capesize', 'Coking coal', 20.1],
] as const
export const observations: Observation[] = series.flatMap(([route, vessel, commodity, rate]) =>
  ['2025-12-01', '2025-12-08', '2025-12-15', '2025-12-22', '2025-12-29'].map((date, index) => ({
    date, route: routes[route], vessel, commodity, rate: Math.round((rate + [0.9, 0.3, 0.65, -0.1, 0][index]) * 100) / 100,
  })))

export const previewDecision = {
  baseline: 2_640_000, optimized: 2_470_000, vessel: 'Panamax', route: routes[1],
  cargoDmt: 120_000, q10: 19.4, q50: 21.2, q90: 24.1,
  forecastOrigin: '2025-12-31', forecastTarget: '2026-01-30',
  disclaimer: 'Illustrative scenario only. No optimization or forecasting model was executed.',
} as const
