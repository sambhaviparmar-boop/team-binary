import type { HistoricalScenario } from './overviewApi'

export type Period = 'day' | 'week' | 'month'
export interface DailyRate { date: string; rate: number; count: number; bdi?: number | null; bpi?: number | null }
export interface Cohort extends HistoricalScenario {
  cargo_tonnes: number | null; start: string; end: string; observation_count: number
  average_rate: number; minimum: number; maximum: number; dates_key: string
}
export type Dimension = 'destination_port' | 'vessel_class' | 'commodity'
const DAY = 86400000
const iso = (time: number) => new Date(time).toISOString().slice(0, 10)

export function bucketStart(date: string, period: Period) {
  if (period === 'month') return date.slice(0, 7) + '-01'
  if (period === 'day') return date
  const time = Date.parse(date)
  return iso(time - ((new Date(time).getUTCDay() + 6) % 7) * DAY)
}
export function nextBucket(date: string, period: Period) {
  const time = new Date(date)
  if (period === 'month') time.setUTCMonth(time.getUTCMonth() + 1)
  else time.setUTCDate(time.getUTCDate() + (period === 'day' ? 1 : 7))
  return iso(time.getTime())
}
export function aggregate(days: DailyRate[], period: Period) {
  const groups = new Map<string, DailyRate[]>()
  for (const day of days) {
    const key = bucketStart(day.date, period)
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(day)
  }
  return Array.from(groups, ([date, rows]) => {
    const count = rows.reduce((n, row) => n + row.count, 0)
    const proxy = (key: 'bdi' | 'bpi') => rows.every(row => row[key] != null)
      ? rows.reduce((n, row) => n + row[key]!, 0) / rows.length : null
    return { date, count, start: rows[0].date, end: rows[rows.length - 1].date, days: rows.length,
      rate: rows.reduce((sum, row) => sum + row.rate * row.count, 0) / count, bdi: proxy('bdi'), bpi: proxy('bpi') }
  })
}
export function indicators(days: DailyRate[]) {
  const tail: number[] = []
  let previous = ''
  for (const day of days) {
    if (!previous || nextBucket(previous, 'day') !== day.date) tail.length = 0
    tail.push(day.rate)
    if (tail.length > 8) tail.shift()
    previous = day.date
  }
  const returns = tail.slice(1).map((v, i) => 100 * (v / tail[i] - 1))
  let volatility = null
  if (returns.length === 7) {
    const mean = returns.reduce((a, b) => a + b, 0) / 7
    volatility = Math.sqrt(returns.reduce((n, v) => n + (v - mean) ** 2, 0) / 6)
  }
  return { change: returns.at(-1) ?? null, mean: tail.length >= 7 ? tail.slice(-7).reduce((a,b) => a+b,0)/7 : null, volatility }
}
export function peers(row: Cohort, rows: Cohort[], dimension: Dimension) {
  const keys: (keyof Cohort)[] = ['origin_port', 'cargo_tonnes', 'dates_key']
  if (dimension !== 'destination_port') keys.push('route_id')
  if (dimension !== 'commodity') keys.push('commodity')
  if (dimension !== 'vessel_class') keys.push('vessel_class')
  return rows.filter(other => row.cargo_tonnes != null && other[dimension] !== row[dimension] && keys.every(k => row[k] === other[k]))
}
export function csv(rows: (string | number | null)[][]) {
  return rows.map(row => row.map(cell => {
    let value = String(cell ?? '')
    if (typeof cell === 'string' && /^(?:\s*[=+@-]|[\t\r\n])/.test(value)) value = "'" + value
    return '"' + value.replaceAll('"','""') + '"'
  }).join(',')).join('\r\n')
}
export function downloadCsv(filename: string, rows: (string | number | null)[][]) {
  const url = URL.createObjectURL(new Blob([csv(rows)], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
