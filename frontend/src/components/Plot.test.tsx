import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Plot, clampRange, computeNavigationRange, dateBounds, parseRelayoutRange } from './Plot'

const { relayout, newPlot, purge, resize, onSpy, removeListenerSpy } = vi.hoisted(() => {
  const onSpy = vi.fn()
  const removeListenerSpy = vi.fn()
  return {
    relayout: vi.fn().mockResolvedValue(undefined),
    newPlot: vi.fn().mockImplementation(async (el: HTMLElement) => {
      return Object.assign(el, { on: onSpy, removeListener: removeListenerSpy })
    }),
    purge: vi.fn(),
    resize: vi.fn(),
    onSpy,
    removeListenerSpy,
  }
})

vi.mock('plotly.js-basic-dist-min', () => ({
  default: { newPlot, purge, relayout, Plots: { resize } },
}))

class MockResizeObserver {
  observe() {}
  disconnect() {}
}

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', MockResizeObserver)
  relayout.mockClear()
  newPlot.mockClear()
  purge.mockClear()
  onSpy.mockClear()
  removeListenerSpy.mockClear()
})

afterEach(cleanup)

const range10 = [
  { date: '2025-01-01' },
  { date: '2025-01-05' },
  { date: '2025-01-11' },
]

it('returns null bounds for empty, single-date, or invalid dates', () => {
  expect(dateBounds([])).toBeNull()
  expect(dateBounds([{ date: '2025-01-01' }])).toBeNull()
  expect(dateBounds([{ date: 'not-a-date' }])).toBeNull()
})

it('clamps inverted, oversized, and out-of-range navigation bounds safely', () => {
  const b = dateBounds(range10)!
  expect(clampRange(b.end, b.start, b)).toEqual(b)
  expect(clampRange(b.start - 500_000_000, b.start + 86_400_000, b).start).toBe(b.start)
  expect(clampRange(b.end - 86_400_000, b.end + 500_000_000, b).end).toBe(b.end)
})

it('zooms in, pans within bounds, zooms out to full range, and resets', () => {
  const b = dateBounds(range10)!
  const z1 = computeNavigationRange('zoom-in', null, b)!
  expect(z1.end - z1.start).toBe((b.end - b.start) / 2)
  const earlier = computeNavigationRange('earlier', z1, b)!
  expect(earlier.start).toBe(b.start)
  const later = computeNavigationRange('later', earlier, b)!
  expect(later.end).toBeLessThanOrEqual(b.end)
  expect(computeNavigationRange('zoom-out', z1, b)).toBeNull()
  expect(computeNavigationRange('reset', z1, b)).toBeNull()
})

it('disables all navigation controls for empty and single-point datasets', () => {
  const { rerender } = render(<Plot data={[]} layout={{}} dates={[]} label="Empty chart" />)
  for (const name of ['Zoom in', 'Zoom out', 'Pan earlier', 'Pan later', 'Reset chart']) {
    expect((screen.getByRole('button', { name }) as HTMLButtonElement).disabled).toBe(true)
  }
  rerender(<Plot data={[]} layout={{}} dates={[{ date: '2025-01-01' }]} label="Single chart" />)
  expect((screen.getByRole('button', { name: 'Zoom in' }) as HTMLButtonElement).disabled).toBe(true)
})

it('updates enabled states on zoom/pan/reset and resets cleanly when dates change', async () => {
  const user = userEvent.setup()
  const data = [{ type: 'scatter' as const, x: range10.map(d => d.date), y: [10, 12, 14] }]
  const { rerender } = render(<Plot data={data} layout={{}} dates={range10} label="Trend chart" />)
  await waitFor(() => expect(newPlot).toHaveBeenCalledTimes(1))

  const zoomIn = screen.getByRole('button', { name: 'Zoom in' }) as HTMLButtonElement
  const zoomOut = screen.getByRole('button', { name: 'Zoom out' }) as HTMLButtonElement
  const panEarlier = screen.getByRole('button', { name: 'Pan earlier' }) as HTMLButtonElement
  const panLater = screen.getByRole('button', { name: 'Pan later' }) as HTMLButtonElement
  const reset = screen.getByRole('button', { name: 'Reset chart' }) as HTMLButtonElement

  expect(zoomIn.disabled).toBe(false)
  expect(zoomOut.disabled).toBe(true)
  expect(panEarlier.disabled).toBe(true)
  expect(panLater.disabled).toBe(true)
  expect(reset.disabled).toBe(true)

  await user.click(zoomIn)
  expect(relayout).toHaveBeenCalledTimes(1)
  expect(zoomOut.disabled).toBe(false)
  expect(panEarlier.disabled).toBe(false)
  expect(panLater.disabled).toBe(false)
  expect(reset.disabled).toBe(false)

  await user.click(reset)
  expect(relayout).toHaveBeenLastCalledWith(expect.anything(), { 'xaxis.autorange': true, 'yaxis.autorange': true })
  expect(zoomOut.disabled).toBe(true)
  expect(reset.disabled).toBe(true)

  // Zoom again, then change dataset — navigation state must reset cleanly
  await user.click(zoomIn)
  expect(reset.disabled).toBe(false)
  rerender(<Plot data={[...data]} layout={{}} dates={[{ date: '2025-02-01' }, { date: '2025-02-28' }]} label="Updated chart" />)
  await waitFor(() => expect(reset.disabled).toBe(true))
})

it('parses native plotly_relayout zoom, pan, autorange, and invalid payloads safely', () => {
  const b = dateBounds(range10)!
  const zoomed = parseRelayoutRange({ 'xaxis.range[0]': '2025-01-03 00:00:00', 'xaxis.range[1]': '2025-01-08 00:00:00' }, b, null)!
  expect(zoomed.start).toBe(Date.parse('2025-01-03T00:00:00Z'))
  expect(zoomed.end).toBe(Date.parse('2025-01-08T00:00:00Z'))
  const partial = parseRelayoutRange({ 'xaxis.range[0]': '2025-01-04T00:00:00Z' }, b, zoomed)!
  expect(partial.start).toBe(Date.parse('2025-01-04T00:00:00Z'))
  expect(partial.end).toBe(zoomed.end)
  expect(parseRelayoutRange({ 'xaxis.autorange': true }, b, zoomed)).toBeNull()
  expect(parseRelayoutRange({ 'yaxis.range': [1, 2] }, b, zoomed)).toBeUndefined()
  expect(parseRelayoutRange({ 'xaxis.range': ['bad', '2025-01-05'] }, b, zoomed)).toBeUndefined()
})

it('syncs native relayout events to buttons without calling relayout recursively and cleans up listener', async () => {
  const data = [{ type: 'scatter' as const, x: range10.map(d => d.date), y: [10, 12, 14] }]
  const { unmount } = render(<Plot data={data} layout={{}} dates={range10} label="Sync chart" />)
  await waitFor(() => expect(onSpy).toHaveBeenCalledWith('plotly_relayout', expect.any(Function)))
  const handler = onSpy.mock.calls[0][1] as (e: Record<string, unknown>) => void

  const zoomOut = screen.getByRole('button', { name: 'Zoom out' }) as HTMLButtonElement
  const reset = screen.getByRole('button', { name: 'Reset chart' }) as HTMLButtonElement
  expect(zoomOut.disabled).toBe(true)

  handler({ 'xaxis.range': ['2025-01-03T00:00:00Z', '2025-01-07T00:00:00Z'] })
  await waitFor(() => expect(zoomOut.disabled).toBe(false))
  expect(reset.disabled).toBe(false)
  expect(relayout).not.toHaveBeenCalled()

  handler({ 'xaxis.autorange': true })
  await waitFor(() => expect(zoomOut.disabled).toBe(true))
  expect(relayout).not.toHaveBeenCalled()

  unmount()
  expect(removeListenerSpy).toHaveBeenCalledWith('plotly_relayout', handler)
})
