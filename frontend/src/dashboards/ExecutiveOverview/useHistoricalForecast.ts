import { useEffect, useState } from 'react'
import { loadHistoricalForecast, OverviewApiError } from './overviewApi'
import type { ForecastOverviewResponse, ForecastRequestParams } from './overviewApi'

export interface HistoricalForecastState {
  status: 'loading' | 'ready' | 'empty' | 'error'
  data: ForecastOverviewResponse | null
  error: { code: string; message: string } | null
}

export function useHistoricalForecast(params: ForecastRequestParams, refresh: number, enabled: boolean): HistoricalForecastState {
  const requestKey = JSON.stringify([params, refresh, enabled])
  const [state, setState] = useState<{ key: string } & HistoricalForecastState>({
    key: requestKey, status: 'loading', data: null, error: null,
  })

  useEffect(() => {
    if (!enabled) {
      setState({ key: requestKey, status: 'empty', data: null, error: null })
      return
    }
    let disposed = false
    const controller = new AbortController()
    const timeout = window.setTimeout(() => {
      controller.abort()
      if (!disposed) setState({ key: requestKey, status: 'error', data: null,
        error: { code: 'TIMEOUT', message: 'Forecast request timed out. Retry or narrow the scenario.' } })
    }, 60000)
    setState({ key: requestKey, status: 'loading', data: null, error: null })

    void loadHistoricalForecast(params, controller.signal)
      .then(data => {
        if (!disposed && !controller.signal.aborted) {
          setState({ key: requestKey, status: data.status === 'ready' ? 'ready' : 'empty', data, error: null })
        }
      })
      .catch((error: unknown) => {
        if (disposed) return
        if (controller.signal.aborted) {
          setState({
            key: requestKey, status: 'error', data: null,
            error: { code: 'TIMEOUT', message: 'Forecast request timed out. Retry or narrow the scenario.' },
          })
          return
        }
        const detail = error instanceof OverviewApiError
          ? { code: error.code, message: error.message }
          : { code: 'NETWORK_ERROR', message: 'Forecast endpoint is unreachable.' }
        setState({ key: requestKey, status: 'error', data: null, error: detail })
      })
      .finally(() => window.clearTimeout(timeout))

    return () => {
      disposed = true
      controller.abort()
      window.clearTimeout(timeout)
    }
  }, [requestKey, enabled])

  return state.key === requestKey ? state : { status: 'loading', data: null, error: null }
}
