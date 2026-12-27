import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const forecastButton = (page: import('@playwright/test').Page) => page.getByRole('button', { name: 'Generate Forecast' })

function parseCsv(text: string): string[][] {
  const source = text.replace(/^\uFEFF/, '')
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let quoted = false
  for (let index = 0; index < source.length; index += 1) {
    const character = source[index]
    if (quoted) {
      if (character === '"' && source[index + 1] === '"') { field += '"'; index += 1 }
      else if (character === '"') quoted = false
      else field += character
    } else if (character === '"') quoted = true
    else if (character === ',') { row.push(field); field = '' }
    else if (character === '\n') { row.push(field.replace(/\r$/, '')); rows.push(row); row = []; field = '' }
    else field += character
  }
  if (field || row.length) { row.push(field.replace(/\r$/, '')); rows.push(row) }
  return rows.filter((item) => item.some((value) => value.length > 0))
}

async function downloadedCsv(download: import('@playwright/test').Download): Promise<string[][]> {
  const path = await download.path()
  expect(path).not.toBeNull()
  return parseCsv(await readFile(path!, 'utf8'))
}

test.beforeEach(async ({ page }) => {
  await page.goto('/freight-forecasting')
  await expect(page.getByRole('heading', { name: 'Freight Forecasting' })).toBeVisible()
  await expect(page.getByText('API connected')).toBeVisible()
  await expect(forecastButton(page)).toBeEnabled()
})

test('E2E 01 — dashboard loads with live API process health', async ({ page }) => {
  const healthResponsePromise = page.waitForResponse((response) => response.url().endsWith('/api/v1/health'))
  await page.reload()
  const healthResponse = await healthResponsePromise
  expect(healthResponse.status()).toBe(200)
  expect((await healthResponse.json()).status).toBe('ok')
  await expect(page.getByText('API connected')).toBeVisible()
  await expect(page.getByText('12 verified research scenarios')).toBeVisible()
})

test('E2E 02 — supported 30-day forecast returns ordered quantiles', async ({ page }) => {
  await forecastButton(page).click()
  await expect(page.getByText('Forecast response matches the current controls.')).toBeVisible()
  const summary = page.getByRole('region', { name: 'Forecast summary' })
  await expect(summary.getByText(/Q10 · Lower estimate/)).toBeVisible()
  await expect(summary.getByText(/Q50 · Median estimate/)).toBeVisible()
  await expect(summary.getByText(/Q90 · Upper estimate/)).toBeVisible()
  await expect(page.getByText('Permanent history: Saved.')).toBeVisible()
})

test('E2E 03 — supported 60-day forecast is selectable and generated', async ({ page }) => {
  await page.getByLabel('Forecast horizon').selectOption('60')
  await forecastButton(page).click()
  await expect(page.getByText('Forecast response matches the current controls.')).toBeVisible()
  await expect(page.getByText(/60-day forecast/).first()).toBeVisible()
})

test('E2E 04 — selecting Capesize keeps a verified route and commodity', async ({ page }) => {
  await page.getByLabel('Shipping route').selectOption('AUS-HYD-PRD')
  await page.getByLabel('Vessel class').selectOption('Capesize')
  await expect(page.getByLabel('Commodity', { exact: true })).toHaveValue('coking_coal')
  await forecastButton(page).click()
  await expect(page.getByText('Forecast response matches the current controls.')).toBeVisible()
})

test('E2E 05 — history uses the requested synthetic research source', async ({ page }) => {
  await expect(page.getByText(/365 synthetic observations/)).toBeVisible()
  await expect(page.getByText(/latest 2025-12-31/)).toBeVisible()
})

test('E2E 06 — PostgreSQL source returns real historical rows and leaves forecasts unchanged', async ({ page }) => {
  const historyResponsePromise = page.waitForResponse((response) => {
    if (!response.url().includes('/api/v1/forecasts/history') || response.request().method() !== 'GET') return false
    return new URL(response.url()).searchParams.get('source') === 'database'
  })
  await page.getByLabel('Historical source').selectOption('database')
  const response = await historyResponsePromise
  expect(response.status()).toBe(200)
  const api = await response.json()
  expect(api.source).toBe('database')
  expect(api.observation_count).toBe(365)
  expect(api.route_id).toBe('AUS-HYD-HLD')
  expect(api.data_classification).toBe('synthetic')
  expect(api.currency).toBe('USD')
  expect(api.rate_unit).toBe('USD/DMT')
  expect(api.latest_available_observation_date).toBe('2025-12-31')
  await expect(page.getByText('Database (read-only)')).toBeVisible()
  await expect(page.getByText(/Approved read-only PostgreSQL historical data · synthetic · 365 actual observations/)).toBeVisible()

  const forecastResponsePromise = page.waitForResponse((item) => item.url().endsWith('/api/v1/forecasts') && item.request().method() === 'POST')
  await forecastButton(page).click()
  const forecastResponse = await forecastResponsePromise
  expect(forecastResponse.status()).toBe(200)
  const forecast = await forecastResponse.json()
  expect(forecast.target_date).toBe('2026-01-30')
  expect(forecast.horizon_days).toBe(30)
  expect(forecast.observation_source).toContain('research CSV')
  expect(forecast.data_classification).toBe('synthetic')
})

test('E2E 07 — horizon comparison returns two independent outputs', async ({ page }) => {
  await page.getByRole('button', { name: 'Compare horizons' }).click()
  await expect(page.getByText(/30-day ·/)).toBeVisible()
  await expect(page.getByText(/60-day ·/)).toBeVisible()
  await expect(page.getByText(/separate model output/)).toBeVisible()
})

test('E2E 08 — forecast interpretation and uncertainty are present', async ({ page }) => {
  await forecastButton(page).click()
  await expect(page.getByText(/prediction interval/i).first()).toBeVisible()
  await expect(page.getByText(/synthetic research/i).first()).toBeVisible()
})

test('E2E 09 — forecast history survives browser refresh', async ({ page }) => {
  const responsePromise = page.waitForResponse((response) => response.url().endsWith('/api/v1/forecasts') && response.request().method() === 'POST')
  await forecastButton(page).click()
  const response = await responsePromise
  const forecast = await response.json()
  expect(forecast.persistence_status).toBe('saved')
  await expect(page.getByRole('table').getByText(forecast.request_id)).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Forecast history' })).toBeVisible()
  await expect(page.getByRole('table').getByText(forecast.request_id)).toBeVisible()
})

test('E2E 10 — filtered forecast history downloads a CSV file', async ({ page }) => {
  const responsePromise = page.waitForResponse((response) => response.url().endsWith('/api/v1/forecasts') && response.request().method() === 'POST')
  await forecastButton(page).click()
  const response = await responsePromise
  expect(response.status()).toBe(200)
  const api = await response.json()
  const runsPromise = page.waitForResponse((item) => item.url().includes('/api/v1/forecasts/runs?') && item.request().method() === 'GET')
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export filtered' }).click()
  const runsResponse = await runsPromise
  expect(runsResponse.status()).toBe(200)
  const download = await downloadPromise
  expect(download.suggestedFilename()).toMatch(/^FreightIQ_Saved_Forecasts_filtered_.*\.csv$/)
  const rows = await downloadedCsv(download)
  expect(rows[0]).toContain('forecast_id')
  const apiRecord = rows.slice(1).map((row) => Object.fromEntries(rows[0].map((header, index) => [header, row[index]]))).find((item) => item.forecast_id === api.request_id)
  expect(apiRecord).toBeDefined()
  expect(apiRecord?.route_id).toBe(api.route_id)
  expect(apiRecord?.forecast_origin).toBe(api.as_of_date)
  expect(apiRecord?.forecast_target).toBe(api.target_date)
  expect(Number(apiRecord?.horizon_days)).toBe(api.horizon_days)
  expect(Number(apiRecord?.calibrated_q10)).toBeCloseTo(Number(api.q10_calibrated), 8)
  expect(Number(apiRecord?.calibrated_q50)).toBeCloseTo(Number(api.q50), 8)
  expect(Number(apiRecord?.calibrated_q90)).toBeCloseTo(Number(api.q90_calibrated), 8)
  expect(apiRecord?.data_classification).toBe(api.data_classification)
})

test('E2E 11 — comparison CSV downloads both 30/60-day records', async ({ page }) => {
  const forecastResponse = (horizon: number) => page.waitForResponse((response) => {
    if (!response.url().endsWith('/api/v1/forecasts') || response.request().method() !== 'POST') return false
    return response.request().postDataJSON().horizon_days === horizon
  })
  const shortResponsePromise = forecastResponse(30)
  const longResponsePromise = forecastResponse(60)
  await page.getByRole('button', { name: 'Compare horizons' }).click()
  const [shortResponse, longResponse] = await Promise.all([shortResponsePromise, longResponsePromise])
  expect(shortResponse.status()).toBe(200)
  expect(longResponse.status()).toBe(200)
  const apiForecasts = await Promise.all([shortResponse.json(), longResponse.json()])
  await expect(page.getByText(/60-day ·/)).toBeVisible()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export Comparison CSV' }).click()
  const download = await downloadPromise
  const rows = await downloadedCsv(download)
  const horizonColumn = rows[0].indexOf('forecast_horizon_days')
  expect(horizonColumn).toBeGreaterThanOrEqual(0)
  expect(rows.slice(1).map((row) => row[horizonColumn])).toEqual(['30', '60'])
  const records = rows.slice(1).map((row) => Object.fromEntries(rows[0].map((header, index) => [header, row[index]])))
  for (const api of apiForecasts) {
    const record = records.find((candidate) => Number(candidate.forecast_horizon_days) === api.horizon_days)
    expect(record).toBeDefined()
    expect(record?.route_id).toBe(api.route_id)
    expect(record?.forecast_origin_date).toBe(api.as_of_date)
    expect(record?.forecast_target_date).toBe(api.target_date)
    expect(Number(record?.q10)).toBeCloseTo(Number(api.q10_calibrated), 8)
    expect(Number(record?.q50)).toBeCloseTo(Number(api.q50), 8)
    expect(Number(record?.q90)).toBeCloseTo(Number(api.q90_calibrated), 8)
    expect(record?.data_classification).toBe(api.data_classification)
  }
})

test('E2E 16 — individual forecast download matches its actual API response', async ({ page }) => {
  const responsePromise = page.waitForResponse((response) => response.url().endsWith('/api/v1/forecasts') && response.request().method() === 'POST')
  await forecastButton(page).click()
  const response = await responsePromise
  expect(response.status()).toBe(200)
  const api = await response.json()
  await expect(page.getByRole('button', { name: 'Download Forecast CSV' })).toBeEnabled()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download Forecast CSV' }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toContain(`${api.horizon_days}D_${api.as_of_date}`)
  const rows = await downloadedCsv(download)
  const record = Object.fromEntries(rows[0].map((header, index) => [header, rows[1][index]]))
  expect(record.route_id).toBe(api.route_id)
  expect(record.forecast_origin_date).toBe(api.as_of_date)
  expect(record.forecast_target_date).toBe(api.target_date)
  expect(Number(record.forecast_horizon_days)).toBe(api.horizon_days)
  expect(Number(record.calibrated_q10)).toBeCloseTo(Number(api.q10_calibrated), 8)
  expect(Number(record.q50)).toBeCloseTo(Number(api.q50), 8)
  expect(Number(record.calibrated_q90)).toBeCloseTo(Number(api.q90_calibrated), 8)
  expect(record.data_classification).toBe(api.data_classification)
  expect(record.model_sha256).toBe(api.model_sha256)
})

test('E2E 17 — historical CSV download matches its actual API response', async ({ page }) => {
  const historyResponsePromise = page.waitForResponse((response) => {
    if (!response.url().includes('/api/v1/forecasts/history') || response.request().method() !== 'GET') return false
    return new URL(response.url()).searchParams.get('end_date') === '2025-12-30'
  })
  await page.getByLabel('History end date').fill('2025-12-30')
  const response = await historyResponsePromise
  expect(response.status()).toBe(200)
  const api = await response.json()
  await expect(page.getByText(new RegExp(`${api.observation_count} synthetic observations`))).toBeVisible()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download Historical Data CSV' }).click()
  const download = await downloadPromise
  const rows = await downloadedCsv(download)
  expect(rows).toHaveLength(api.observation_count + 1)
  const headers = rows[0]
  const dateColumn = headers.indexOf('assessment_date')
  const rateColumn = headers.indexOf('historical_freight_rate')
  const routeColumn = headers.indexOf('route_id')
  expect(dateColumn).toBeGreaterThanOrEqual(0)
  expect(rateColumn).toBeGreaterThanOrEqual(0)
  expect(routeColumn).toBeGreaterThanOrEqual(0)
  rows.slice(1).forEach((row, index) => {
    const point = api.observations[index]
    expect(row[dateColumn]).toBe(point.assessment_date)
    expect(Number(row[rateColumn])).toBeCloseTo(Number(point.freight_rate), 8)
    expect(row[routeColumn]).toBe(api.route_id)
  })
})

test('E2E 18 — persisted history export contains both horizon responses', async ({ page }) => {
  const captured: Array<Record<string, unknown>> = []
  for (const horizon of ['30', '60']) {
    await page.getByLabel('Forecast horizon').selectOption(horizon)
    const responsePromise = page.waitForResponse((response) => response.url().endsWith('/api/v1/forecasts') && response.request().method() === 'POST')
    await forecastButton(page).click()
    const response = await responsePromise
    expect(response.status()).toBe(200)
    captured.push(await response.json())
    await expect(page.getByText('Forecast response matches the current controls.')).toBeVisible()
  }
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export all' }).click()
  const download = await downloadPromise
  const rows = await downloadedCsv(download)
  const headers = rows[0]
  for (const api of captured) {
    const record = rows.slice(1).map((row) => Object.fromEntries(headers.map((header, index) => [header, row[index]])))
      .find((item) => item.forecast_id === api.request_id)
    expect(record).toBeDefined()
    expect(record?.forecast_origin).toBe(api.as_of_date)
    expect(record?.forecast_target).toBe(api.target_date)
    expect(Number(record?.calibrated_q10)).toBeCloseTo(Number(api.q10_calibrated), 8)
    expect(Number(record?.calibrated_q50)).toBeCloseTo(Number(api.q50), 8)
    expect(Number(record?.calibrated_q90)).toBeCloseTo(Number(api.q90_calibrated), 8)
  }
})

test('E2E 12 — reset filters restores the documented default selection', async ({ page }) => {
  await page.getByLabel('Forecast horizon').selectOption('60')
  await page.getByRole('button', { name: 'Reset filters' }).click()
  await expect(page.getByLabel('Forecast horizon')).toHaveValue('30')
  await expect(page.getByLabel('Shipping route')).toHaveValue('AUS-HYD-HLD')
})

test('E2E 13 — unavailable API shows an error and retry recovers', async ({ page }) => {
  let healthCalls = 0
  await page.route('**/api/v1/health', async (route) => {
    healthCalls += 1
    if (healthCalls === 1) await route.abort()
    else await route.continue()
  })
  await page.reload()
  await expect(page.getByText('API unavailable')).toBeVisible()
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByText('API connected')).toBeVisible()
})

test('E2E 14 — controls prevent a future origin beyond the last observation', async ({ page }) => {
  const origin = page.getByLabel('Forecast origin date')
  await expect(origin).toHaveAttribute('max', '2025-12-31')
  await origin.fill('2026-01-01')
  await expect(page.getByText(/origin date within the available research observation range/i)).toBeVisible()
  await expect(forecastButton(page)).toBeDisabled()
})

test('E2E 15 — desktop/tablet/mobile widths have no horizontal overflow', async ({ page }) => {
  for (const width of [1920, 1440, 1024, 820, 390]) {
    await page.setViewportSize({ width, height: 900 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  }
})

test('E2E 19 — the three team-owned dashboard placeholder routes remain functional', async ({ page }) => {
  for (const [path, title] of [
    ['/executive-overview', 'Executive Overview'],
    ['/vessel-optimization', 'Vessel & Berth Optimization'],
    ['/system-monitoring', 'Data & System Monitoring'],
  ]) {
    await page.goto(path)
    await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
  }
})

test('E2E 20 — an unavailable selected database reports an error without CSV fallback', async ({ page }) => {
  const requestedSources: string[] = []
  page.on('request', (request) => {
    if (request.url().includes('/api/v1/forecasts/history')) {
      requestedSources.push(new URL(request.url()).searchParams.get('source') ?? '')
    }
  })
  await page.route('**/api/v1/forecasts/history**', async (route) => {
    const url = new URL(route.request().url())
    if (url.searchParams.get('source') === 'database') {
      await route.fulfill({
        status: 503,
        contentType: 'application/json',
        body: JSON.stringify({ error: { code: 'historical_source_unavailable', message: 'The explicitly selected database historical source is unavailable; no fallback was used.' } }),
      })
    } else {
      await route.continue()
    }
  })
  await page.getByLabel('Historical source').selectOption('database')
  await expect(page.getByRole('alert').filter({ hasText: /no fallback was used/i })).toBeVisible()
  await expect(page.getByLabel('Historical source')).toHaveValue('database')
  await expect.poll(() => requestedSources).toEqual(['database'])
})

test('E2E 21 — PostgreSQL historical CSV matches its live API response', async ({ page }) => {
  const historyResponsePromise = page.waitForResponse((response) => {
    if (!response.url().includes('/api/v1/forecasts/history') || response.request().method() !== 'GET') return false
    return new URL(response.url()).searchParams.get('source') === 'database'
  })
  await page.getByLabel('Historical source').selectOption('database')
  const response = await historyResponsePromise
  expect(response.status()).toBe(200)
  const api = await response.json()
  await expect(page.getByText('Database (read-only)')).toBeVisible()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download Historical Data CSV' }).click()
  const download = await downloadPromise
  const rows = await downloadedCsv(download)
  expect(rows).toHaveLength(api.observation_count + 1)
  const headers = rows[0]
  const dateColumn = headers.indexOf('assessment_date')
  const rateColumn = headers.indexOf('historical_freight_rate')
  const sourceColumn = headers.indexOf('data_source')
  const provenanceColumn = headers.indexOf('source_identifier')
  const classificationColumn = headers.indexOf('data_classification')
  for (const column of [dateColumn, rateColumn, sourceColumn, provenanceColumn, classificationColumn]) {
    expect(column).toBeGreaterThanOrEqual(0)
  }
  rows.slice(1).forEach((row, index) => {
    const point = api.observations[index]
    expect(row[dateColumn]).toBe(point.assessment_date)
    expect(Number(row[rateColumn])).toBeCloseTo(Number(point.freight_rate), 8)
    expect(row[sourceColumn]).toBe('database')
    expect(row[provenanceColumn]).toBe(point.source_identity)
    expect(row[classificationColumn]).toBe(point.data_classification)
  })
})

test('E2E 22 — replaying one idempotency key returns the same saved forecast', async ({ page }) => {
  const result = await page.evaluate(async () => {
    const key = crypto.randomUUID()
    const payload = { route_id: 'AUS-HYD-HLD', vessel_class: 'Handymax', commodity: 'thermal_coal', as_of_date: '2025-12-31', horizon_days: 60 }
    const send = () => fetch('http://127.0.0.1:8010/api/v1/forecasts', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': key }, body: JSON.stringify(payload),
    })
    const first = await (await send()).json()
    const replay = await (await send()).json()
    return { first, replay }
  })
  expect(result.first.persistence_status).toBe('saved')
  expect(result.replay.persistence_status).toBe('saved')
  expect(result.replay.request_id).toBe(result.first.request_id)
  expect(result.replay.idempotency_key).toBe(result.first.idempotency_key)
})
