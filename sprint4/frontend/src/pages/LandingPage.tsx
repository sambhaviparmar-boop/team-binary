import { Link } from 'react-router-dom'
import { Activity, ArrowRight, BarChart3, Ship, Waves } from 'lucide-react'
import { ApiStatusPanel } from '../components/ApiStatusPanel'
import { useApiHealth } from '../hooks/useApiHealth'

const destinations = [
  { href: '/executive-overview', title: 'Executive Overview', description: 'A clear view of available recommendation and evidence summaries.', icon: BarChart3 },
  { href: '/freight-forecasting', title: 'Freight Forecasting', description: 'Forecast views with explicit source and horizon context.', icon: Waves },
  { href: '/vessel-optimization', title: 'Vessel & Berth Optimization', description: 'Plan and constraint presentation built around existing contracts.', icon: Ship },
  { href: '/system-monitoring', title: 'Data & System Monitoring', description: 'Application availability and evidence provenance.', icon: Activity },
]

export function LandingPage() {
  const health = useApiHealth()

  return (
    <main className="page">
      <section className="hero">
        <div className="eyebrow">FOUNDATION · PHASE 1</div>
        <h1>FreightIQ</h1>
        <p className="hero-copy">A decision-support workspace for freight forecasting and maritime optimization.</p>
        <ApiStatusPanel health={health} />
      </section>

      <section aria-labelledby="dashboards-title" className="dashboard-section">
        <div className="section-heading"><div><div className="eyebrow">WORKSPACES</div><h2 id="dashboards-title">Dashboard areas</h2></div><span className="coming-soon">Foundation routes</span></div>
        <div className="dashboard-grid">
          {destinations.map(({ href, title, description, icon: Icon }) => (
            <Link className="dashboard-card" key={href} to={href}>
              <span className="card-icon"><Icon size={19} aria-hidden="true" /></span>
              <span className="card-copy"><strong>{title}</strong><span>{description}</span></span>
              <ArrowRight className="card-arrow" size={17} aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>
      <footer className="page-footer">Phase 1 foundation · Recommendations and operational data are not presented until verified sources are connected.</footer>
    </main>
  )
}
