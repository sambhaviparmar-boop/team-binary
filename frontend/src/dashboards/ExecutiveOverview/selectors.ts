import type { Observation } from './fixtures'

export interface Filters { start: string; end: string; route: string; vessel: string; commodity: string }
export const initialFilters: Filters = { start: '2025-12-01', end: '2025-12-31', route: 'all', vessel: 'all', commodity: 'all' }
export function selectObservations(rows: Observation[], filters: Filters) {
  return rows.filter(row => row.date >= filters.start && row.date <= filters.end &&
    (filters.route === 'all' || row.route === filters.route) &&
    (filters.vessel === 'all' || row.vessel === filters.vessel) &&
    (filters.commodity === 'all' || row.commodity === filters.commodity))
}
export function summarize(rows: Observation[]) {
  return {
    average: rows.length ? rows.reduce((sum, row) => sum + row.rate, 0) / rows.length : null,
    series: new Set(rows.map(row => `${row.route}/${row.vessel}/${row.commodity}`)).size,
    routes: new Set(rows.map(row => row.route)).size,
    trend: [...new Set(rows.map(row => row.date))].sort().map(date => {
      const matching = rows.filter(row => row.date === date)
      return { date, rate: matching.reduce((sum, row) => sum + row.rate, 0) / matching.length }
    }),
  }
}
