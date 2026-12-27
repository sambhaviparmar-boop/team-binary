import test from 'node:test'
import assert from 'node:assert/strict'
import { observations, provenance } from './fixtures.ts'
import { initialFilters, selectObservations, summarize } from './selectors.ts'

test('default scope contains twelve fixture series and three routes', () => {
  const result = summarize(selectObservations(observations, initialFilters))
  assert.equal(observations.length, 60)
  assert.equal(result.series, 12)
  assert.equal(result.routes, 3)
  assert.equal(result.trend.length, 5)
  assert.equal(provenance.classification, 'SYNTHETIC_UI_FIXTURE')
})

test('combined route, vessel and commodity filters select exactly one series', () => {
  const rows = selectObservations(observations, { ...initialFilters, route: 'Hay Point → Paradip', vessel: 'Panamax', commodity: 'Thermal coal' })
  assert.equal(rows.length, 5)
  assert.equal(summarize(rows).series, 1)
  assert.equal(summarize(rows).routes, 1)
  assert.equal(summarize(rows).average, 21.15)
})

test('date boundaries are inclusive and chart means match selected rows', () => {
  const rows = selectObservations(observations, { ...initialFilters, start: '2025-12-15', end: '2025-12-15' })
  assert.equal(rows.length, 12)
  const result = summarize(rows)
  assert.equal(result.trend.length, 1)
  assert.equal(result.trend[0].rate, result.average)
})

test('unsupported scenario and out-of-coverage dates remain empty', () => {
  assert.equal(selectObservations(observations, { ...initialFilters, route: 'Hay Point → Haldia', vessel: 'Capesize' }).length, 0)
  assert.equal(selectObservations(observations, { ...initialFilters, start: '2026-01-01', end: '2026-01-31' }).length, 0)
  assert.deepEqual(summarize([]), { average: null, series: 0, routes: 0, trend: [] })
})

test('reversed dates cannot produce plausible data', () => {
  assert.equal(selectObservations(observations, { ...initialFilters, start: '2025-12-31', end: '2025-12-01' }).length, 0)
})

test('filtering and aggregation do not mutate source fixtures', () => {
  const before = JSON.stringify(observations)
  summarize(selectObservations(observations, { ...initialFilters, vessel: 'Panamax' }))
  assert.equal(JSON.stringify(observations), before)
})
