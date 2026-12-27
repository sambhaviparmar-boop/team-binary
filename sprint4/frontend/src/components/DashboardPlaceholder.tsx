import { Link } from 'react-router-dom'

export function DashboardPlaceholder({ title }: { title: string }) {
  return (
    <main className="page placeholder-page">
      <div className="eyebrow">SPRINT 4 · FOUNDATION ROUTE</div>
      <h1>{title}</h1>
      <p>This dashboard area is reserved for a later phase. No operational metrics are available in this placeholder.</p>
      <Link className="back-link" to="/">Back to FreightIQ</Link>
    </main>
  )
}
