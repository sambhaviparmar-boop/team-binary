import { afterEach, describe, expect, it, vi } from 'vitest'
import { safeCsvFilename, serializeCsv } from './csvExport'

describe('CSV export formatting', () => {
  it('writes UTF-8 BOM, preserves numeric precision, quotes multiline cells, and escapes formulas in text', () => {
    const csv = serializeCsv(['text', 'numeric', 'multiline'], [['=2+2', 18.69233317083692, 'line one, "quoted"\nline two']])
    expect(csv).toBe('\uFEFFtext,numeric,multiline\r\n\'=2+2,18.69233317083692,"line one, ""quoted""\nline two"\r\n')
  })

  it('uses a safe deterministic CSV filename', () => {
    expect(safeCsvFilename('../../AUS/HYD: 30-day.csv')).toBe('AUS_HYD_30-day.csv')
    expect(safeCsvFilename('')).toBe('FreightIQ_export.csv')
  })
})

describe('CSV browser download lifecycle', () => {
  afterEach(() => vi.restoreAllMocks())

  it('creates a UTF-8 CSV blob, clicks a safe filename, and revokes its URL', async () => {
    const { downloadCsv } = await import('./csvExport')
    const objectUrl = 'blob:freightiq-test'
    const create = vi.spyOn(URL, 'createObjectURL').mockReturnValue(objectUrl)
    const revoke = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    vi.spyOn(window, 'setTimeout').mockImplementation(((callback: TimerHandler) => {
      if (typeof callback === 'function') callback()
      return 1
    }) as typeof window.setTimeout)

    downloadCsv('../AUS/HYD.csv', ['q50'], [[18.69233317083692]])

    expect(create).toHaveBeenCalledWith(expect.any(Blob))
    const blob = create.mock.calls[0][0] as Blob
    expect(blob.type).toBe('text/csv;charset=utf-8')
    const bytes = new Uint8Array(await blob.arrayBuffer())
    expect([...bytes.slice(0, 3)]).toEqual([0xef, 0xbb, 0xbf])
    expect(new TextDecoder().decode(bytes)).toContain('q50\r\n18.69233317083692')
    expect(click).toHaveBeenCalledOnce()
    expect(revoke).toHaveBeenCalledWith(objectUrl)
  })
})
