import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppRoutes } from '../AppRoutes'

function renderApp(path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><AppRoutes /></MemoryRouter></QueryClientProvider>)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('FreightIQ foundation routes', () => {
  it('shows connecting until the health request resolves', async () => {
    let resolveRequest: ((value: { ok: boolean; json: () => Promise<unknown> }) => void) | undefined
    vi.stubGlobal('fetch', vi.fn(() => new Promise<{ ok: boolean; json: () => Promise<unknown> }>((resolve) => { resolveRequest = resolve })))
    renderApp()
    expect(screen.getByText('Connecting')).toBeInTheDocument()
    resolveRequest?.({ ok: true, json: async () => ({ status: 'ok', service: 'freightiq-api', version: '0.1.0' }) })
    expect(await screen.findByText('API connected')).toBeInTheDocument()
  })

  it('renders the landing page without inventing dashboard metrics', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: 'ok', service: 'freightiq-api', version: '0.1.0' }) }))
    renderApp()
    expect(screen.getByRole('heading', { name: 'FreightIQ' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Dashboard areas' })).toBeInTheDocument()
    expect(await screen.findByText('API connected')).toBeInTheDocument()
    expect(screen.queryByText(/\$\d|\d+ vessels|\d+% savings/i)).not.toBeInTheDocument()
  })

  it('shows unavailable on a failed health request and retries against the API', async () => {
    const fetchMock = vi.fn()
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce({ ok: true, json: async () => ({ status: 'ok', service: 'freightiq-api', version: '0.1.0' }) })
    vi.stubGlobal('fetch', fetchMock)
    renderApp()
    expect(await screen.findByText('API unavailable')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /retry/i }))
    expect(await screen.findByText('API connected')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it.each([
    ['/executive-overview', 'Executive Overview'],
    ['/freight-forecasting', 'Freight Forecasting'],
    ['/vessel-optimization', 'Vessel & Berth Optimization'],
    ['/system-monitoring', 'Data & System Monitoring'],
  ])('renders the implemented %s route after its lazy module loads', async (path, title) => {
    vi.stubGlobal('fetch', vi.fn())
    renderApp(path)
    expect(await screen.findByRole('heading', { name: title })).toBeInTheDocument()
    if (path === '/freight-forecasting') {
      expect(await screen.findByRole('button', { name: 'Generate Forecast' })).toBeInTheDocument()
    }
  })
})
