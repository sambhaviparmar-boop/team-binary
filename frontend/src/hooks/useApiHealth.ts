import { useEffect, useState } from 'react'
import { getHealth } from '../services/api'

export function useApiHealth() {
  const [connection, setConnection] = useState<'checking' | 'connected' | 'unavailable'>('checking')
  useEffect(() => {
    let disposed = false
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 5000)
    void getHealth(controller.signal)
      .then(() => { if (!disposed) setConnection('connected') })
      .catch(() => { if (!disposed) setConnection('unavailable') })
      .finally(() => window.clearTimeout(timeout))
    return () => {
      disposed = true
      controller.abort()
      window.clearTimeout(timeout)
    }
  }, [])
  return connection
}
