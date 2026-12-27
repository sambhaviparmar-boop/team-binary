export type CsvCell = string | number | boolean | null | undefined

function safeText(value: string): string {
  return /^[\s]*[=+\-@]/.test(value) ? `'${value}` : value
}

function cellText(value: CsvCell): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : ''
  return safeText(String(value))
}

function escapeCell(value: CsvCell): string {
  const text = cellText(value)
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}

export function serializeCsv(headers: readonly string[], rows: readonly (readonly CsvCell[])[]): string {
  return `\uFEFF${[headers, ...rows].map((row) => row.map(escapeCell).join(',')).join('\r\n')}\r\n`
}

export function safeCsvFilename(filename: string): string {
  const safe = filename.normalize('NFKD').replace(/[^a-zA-Z0-9._-]+/g, '_').replace(/^[._-]+|[._-]+$/g, '').slice(0, 140)
  const stem = safe.replace(/\.csv$/i, '') || 'FreightIQ_export'
  return `${stem}.csv`
}

export function downloadCsv(filename: string, headers: readonly string[], rows: readonly (readonly CsvCell[])[]): void {
  const blob = new Blob([serializeCsv(headers, rows)], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = safeCsvFilename(filename)
  link.hidden = true
  try {
    document.body.append(link)
    link.click()
  } catch {
    URL.revokeObjectURL(url)
    throw new Error('The browser could not start the CSV download.')
  } finally {
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 0)
  }
}
