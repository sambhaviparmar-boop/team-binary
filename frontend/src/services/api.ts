export interface HealthResponse {
  status: 'ok'
  service: 'freightiq-api'
  data_status: 'not_connected'
  operational_ready: false
}

export async function getHealth(signal: AbortSignal): Promise<HealthResponse> {
  const response = await fetch('/api/health', { signal })
  if (!response.ok) throw new Error(`Health check failed (${response.status})`)
  const body: unknown = await response.json()
  if (!body || typeof body !== 'object' ||
      !('status' in body) || body.status !== 'ok' ||
      !('service' in body) || body.service !== 'freightiq-api' ||
      !('data_status' in body) || body.data_status !== 'not_connected' ||
      !('operational_ready' in body) || body.operational_ready !== false) {
    throw new Error('Unexpected health response')
  }
  return body as HealthResponse
}
