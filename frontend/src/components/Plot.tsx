import { useEffect, useMemo, useRef, useState } from 'react'
import type { Data, Layout } from 'plotly.js'
import Plotly from 'plotly.js-basic-dist-min'

const DAY_MS = 86_400_000

export type NavAction = 'zoom-in' | 'zoom-out' | 'earlier' | 'later' | 'reset'
export interface DateRange { start: number; end: number }

export function dateBounds(dates: { date: string }[]): DateRange | null {
  let first = Infinity
  let last = -Infinity
  for (const item of dates) {
    const t = Date.parse(item.date)
    if (!Number.isFinite(t)) continue
    if (t < first) first = t
    if (t > last) last = t
  }
  if (!Number.isFinite(first) || !Number.isFinite(last) || last <= first) return null
  return { start: first, end: last }
}

export function clampRange(start: number, end: number, bounds: DateRange): DateRange {
  const total = bounds.end - bounds.start
  const minSpan = Math.min(DAY_MS, total)
  const rawSpan = Number.isFinite(start) && Number.isFinite(end) && end > start ? end - start : total
  const width = Math.max(minSpan, Math.min(total, rawSpan))
  const safeStart = Number.isFinite(start) ? start : bounds.start
  const left = Math.max(bounds.start, Math.min(bounds.end - width, safeStart))
  return { start: left, end: left + width }
}

export function computeNavigationRange(
  action: NavAction,
  current: DateRange | null,
  bounds: DateRange | null,
): DateRange | null {
  if (!bounds || action === 'reset') return null
  const active = current ? clampRange(current.start, current.end, bounds) : bounds
  const total = bounds.end - bounds.start
  const minSpan = Math.min(DAY_MS, total)
  const span = active.end - active.start
  if (action === 'zoom-in') {
    const width = Math.max(minSpan, span / 2)
    const center = active.start + span / 2
    return clampRange(center - width / 2, center + width / 2, bounds)
  }
  if (action === 'zoom-out') {
    const width = span * 2
    if (width >= total) return null
    const center = active.start + span / 2
    return clampRange(center - width / 2, center + width / 2, bounds)
  }
  const shift = (action === 'earlier' ? -1 : 1) * (span / 2)
  return clampRange(active.start + shift, active.end + shift, bounds)
}

export function parseRelayoutRange(
  event: Record<string, unknown> | null | undefined,
  bounds: DateRange | null,
  current: DateRange | null,
): DateRange | null | undefined {
  if (!bounds || !event || typeof event !== 'object') return undefined
  if (event['xaxis.autorange'] === true) return null
  const parseTs = (value: unknown): number => {
    if (typeof value === 'number') return Number.isFinite(value) ? value : NaN
    if (typeof value !== 'string' || !value) return NaN
    const normalized = value.includes(' ') ? value.replace(' ', 'T') + (value.endsWith('Z') ? '' : 'Z') : value
    return Date.parse(normalized)
  }
  let rawStart: unknown
  let rawEnd: unknown
  if (Array.isArray(event['xaxis.range']) && event['xaxis.range'].length >= 2) {
    rawStart = event['xaxis.range'][0]
    rawEnd = event['xaxis.range'][1]
  } else if ('xaxis.range[0]' in event || 'xaxis.range[1]' in event) {
    const active = current ? clampRange(current.start, current.end, bounds) : bounds
    rawStart = 'xaxis.range[0]' in event ? event['xaxis.range[0]'] : active.start
    rawEnd = 'xaxis.range[1]' in event ? event['xaxis.range[1]'] : active.end
  } else {
    return undefined
  }
  const start = parseTs(rawStart)
  const end = parseTs(rawEnd)
  if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) return undefined
  const clamped = clampRange(start, end, bounds)
  return clamped.start <= bounds.start && clamped.end >= bounds.end ? null : clamped
}

interface PlotProps {
  data: Data[]
  layout: Partial<Layout>
  dates: { date: string }[]
  label: string
}

/** Shared basic Plotly bundle: scatter, bar and pie traces. Memoize data/layout. */
export function Plot({ data, layout, label, dates }: PlotProps) {
  const container = useRef<HTMLDivElement>(null)
  const graph = useRef<Plotly.PlotlyHTMLElement | null>(null)
  const [failed, setFailed] = useState(false)
  const [range, setRange] = useState<DateRange | null>(null)
  const bounds = useMemo(() => dateBounds(dates), [dates])
  const boundsRef = useRef<DateRange | null>(bounds)
  const rangeRef = useRef<DateRange | null>(range)
  boundsRef.current = bounds
  rangeRef.current = range

  useEffect(() => {
    setRange(null)
    rangeRef.current = null
  }, [data, layout, bounds])

  useEffect(() => {
    const host = container.current
    if (!host) return
    let disposed = false
    type RelayoutTarget = Plotly.PlotlyHTMLElement & {
      on?: (event: string, listener: (e: Record<string, unknown>) => void) => void
      removeListener?: (event: string, listener: (e: Record<string, unknown>) => void) => void
    }
    let attached: RelayoutTarget | null = null
    const handleRelayout = (event: Record<string, unknown>) => {
      if (disposed) return
      const next = parseRelayoutRange(event, boundsRef.current, rangeRef.current)
      if (next === undefined) return
      const prev = rangeRef.current
      if (prev === next || (prev && next && prev.start === next.start && prev.end === next.end)) return
      rangeRef.current = next
      setRange(next)
    }
    setFailed(false)
    const element = document.createElement('div')
    host.replaceChildren(element)
    const observer = new ResizeObserver(() => { if (!disposed) Plotly.Plots.resize(element) })
    void Plotly.newPlot(element, data, { autosize: true, ...layout }, {
      displayModeBar: false, responsive: false,
    }).then(figure => {
      if (disposed) {
        Plotly.purge(element)
        return
      }
      attached = figure as RelayoutTarget
      graph.current = figure
      attached.on?.('plotly_relayout', handleRelayout)
      observer.observe(host)
    }).catch(() => { if (!disposed) setFailed(true) })
    return () => {
      graph.current = null
      disposed = true
      attached?.removeListener?.('plotly_relayout', handleRelayout)
      observer.disconnect()
      Plotly.purge(element)
      host.replaceChildren()
    }
  }, [data, layout])

  function navigate(action: NavAction) {
    const element = graph.current
    if (!element || !bounds) return
    const next = computeNavigationRange(action, range, bounds)
    setRange(next)
    if (next === null) {
      void Plotly.relayout(element, { 'xaxis.autorange': true, 'yaxis.autorange': true })
    } else {
      void Plotly.relayout(element, { 'xaxis.range': [new Date(next.start).toISOString(), new Date(next.end).toISOString()] })
    }
  }

  const active = bounds ? (range ? clampRange(range.start, range.end, bounds) : bounds) : null
  const isZoomed = Boolean(bounds && active && (active.start > bounds.start || active.end < bounds.end))
  const minSpan = bounds ? Math.min(DAY_MS, bounds.end - bounds.start) : 0
  const canZoomIn = Boolean(bounds && active && (active.end - active.start) > minSpan)
  const canZoomOut = isZoomed
  const canPanEarlier = Boolean(bounds && active && active.start > bounds.start)
  const canPanLater = Boolean(bounds && active && active.end < bounds.end)
  const canReset = isZoomed

  return (
    <div>
      <div className="eo-analytics-tools" role="group" aria-label="Chart navigation">
        <button type="button" className="fiq-button" disabled={!canZoomIn} onClick={() => navigate('zoom-in')}>Zoom in</button>
        <button type="button" className="fiq-button" disabled={!canZoomOut} onClick={() => navigate('zoom-out')}>Zoom out</button>
        <button type="button" className="fiq-button" disabled={!canPanEarlier} onClick={() => navigate('earlier')}>Pan earlier</button>
        <button type="button" className="fiq-button" disabled={!canPanLater} onClick={() => navigate('later')}>Pan later</button>
        <button type="button" className="fiq-button" disabled={!canReset} onClick={() => navigate('reset')}>Reset chart</button>
      </div>
      <div role="img" aria-label={label}>
        {failed && <p role="status" className="py-16 text-center text-slate-500">Chart unavailable. No data displayed.</p>}
        <div ref={container} className={failed ? 'hidden' : 'min-h-70 w-full'} />
      </div>
    </div>
  )
}
