import { RefreshCw } from 'lucide-react'
import type { useApiHealth } from '../hooks/useApiHealth'

type HealthQuery = ReturnType<typeof useApiHealth>

export function ApiStatusPanel({ health }: { health: HealthQuery }) {
  const state = health.isPending ? 'connecting' : health.isError ? 'unavailable' : 'connected'
  const label = { connecting: 'Connecting', connected: 'API connected', unavailable: 'API unavailable' }[state]

  return (
    <>
      <div className="status-panel" role="status" aria-live="polite">
        <span className={`status-dot ${state}`} aria-hidden="true" />
        <span className="status-copy"><strong>Sprint 4 application</strong><span>{label}</span></span>
        {health.isError && <button className="retry-button" onClick={() => void health.refetch()} disabled={health.isFetching}>
          <RefreshCw size={15} aria-hidden="true" /> Retry
        </button>}
      </div>
      {health.isError && <p className="status-detail">The API did not respond. Check that the local backend is running, then retry.</p>}
      {health.data && <p className="status-detail">Health endpoint: {health.data.service} · {health.data.status}</p>}
    </>
  )
}
