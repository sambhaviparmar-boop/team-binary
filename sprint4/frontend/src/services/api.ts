import type { ApiHealth } from '../types/api'

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
const requestTimeoutMs = 4000

export async function getApiHealth(): Promise<ApiHealth> {
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), requestTimeoutMs)
  try {
    const response = await fetch(`${apiBaseUrl}/api/v1/health`, {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    })
    if (!response.ok) throw new Error(`Health request failed (${response.status})`)
    const health: unknown = await response.json()
    if (!isApiHealth(health)) throw new Error('Health response was not recognized')
    return health
  } finally {
    window.clearTimeout(timeout)
  }
}

function isApiHealth(value: unknown): value is ApiHealth {
  if (typeof value !== 'object' || value === null) return false
  const result = value as Record<string, unknown>
  return result.status === 'ok' && typeof result.service === 'string' && typeof result.version === 'string'
}
