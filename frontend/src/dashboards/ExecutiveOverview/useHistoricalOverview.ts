import { useEffect, useRef, useState } from 'react'
import { loadHistoricalOverview, OverviewApiError } from './overviewApi'
import type { HistoricalBundle, HistoricalFilterOptions, HistoricalFilters, HistoricalSource } from './overviewApi'

export interface HistoricalLoadState { status: 'loading' | 'ready' | 'empty' | 'error'; data: HistoricalBundle | null; error: OverviewApiError | null }

export function useHistoricalOverview(source: HistoricalSource, filters: HistoricalFilters, refresh: number) {
  const requestKey = JSON.stringify([source, filters, refresh])
  const [state, setState] = useState<HistoricalLoadState & { requestKey: string }>({ status: 'loading', data: null, error: null, requestKey })
  // Keep only same-source option labels while reloading; never retain KPI values.
  const registry = useRef<{ source: HistoricalSource; options: HistoricalFilterOptions } | null>(null)
  useEffect(() => {
    let disposed = false
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 60000)
    setState({ status: 'loading', data: null, error: null, requestKey })
    void loadHistoricalOverview(source, filters, controller.signal)
      .then(data => {
        if (!disposed) {
          registry.current = { source, options: data.options }
          setState({ status: data.overview.status, data, error: null, requestKey })
        }
      })
      .catch((error: unknown) => {
        if (!disposed) setState({ status: 'error', data: null, error: error instanceof OverviewApiError ? error : new OverviewApiError(controller.signal.aborted ? 'TIMEOUT' : 'NETWORK_ERROR', controller.signal.aborted ? 'Historical request timed out. Retry or check the selected source.' : 'Historical API is unreachable. Check the backend and retry.'), requestKey })
      })
      .finally(() => window.clearTimeout(timeout))
    return () => { disposed = true; controller.abort(); window.clearTimeout(timeout) }
  }, [source, filters, refresh, requestKey])
  const visible: HistoricalLoadState = state.requestKey === requestKey ? state : { status: 'loading', data: null, error: null }
  return { ...visible, options: visible.data?.options ?? (registry.current?.source === source ? registry.current.options : null) }
}
