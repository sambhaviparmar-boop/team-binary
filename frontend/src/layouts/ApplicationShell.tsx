import type { ReactNode } from 'react'
import { useState } from 'react'
import { useApiHealth } from '../hooks/useApiHealth'

export const destinations = [
  { id: 'executive-overview', label: 'Executive overview', icon: '▦', number: '01' },
  { id: 'freight-forecasting', label: 'Freight forecasting', icon: '⌁', number: '02' },
  { id: 'vessel-optimization', label: 'Vessel optimization', icon: '◇', number: '03' },
  { id: 'system-monitoring', label: 'System monitoring', icon: '▥', number: '04' },
]

export function ApplicationShell({ page, children }: { page: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const health = useApiHealth()
  return <div className="fiq-shell">
    <a className="fiq-skip" href="#main-content" onClick={event => { event.preventDefault(); document.getElementById('main-content')?.focus() }}>Skip to content</a>
    <aside className={`fiq-sidebar ${open ? 'is-open' : ''}`} aria-label="Application sidebar">
      <a className="fiq-brand" href="#/executive-overview"><span className="fiq-brand-mark" aria-hidden="true">≈</span><span>Freight<span className="fiq-brand-accent">IQ</span><small>MARITIME INTELLIGENCE</small></span></a>
      <p className="fiq-nav-heading">WORKSPACE</p>
      <nav aria-label="Dashboards">{destinations.map(item => <a key={item.id} href={`#/${item.id}`} aria-current={page === item.id ? 'page' : undefined} onClick={() => setOpen(false)}><span aria-hidden="true" className="fiq-nav-icon">{item.icon}</span><span>{item.label}</span><small>{item.number}</small></a>)}</nav>
      <div className="fiq-sidebar-note"><span className="fiq-dot" /> Research workspace<p>Decision support under development. Operational use is not approved.</p></div>
      <div className="fiq-sidebar-footer"><span className="fiq-avatar">FI</span><div>FreightIQ research<small>Local research · Phase 3</small></div></div>
    </aside>
    <div className="fiq-workspace">
      <header className="fiq-topbar"><div className="fiq-breadcrumb"><button className="fiq-menu" aria-label="Toggle navigation" aria-expanded={open} onClick={() => setOpen(!open)}>☰</button><span>Workspace</span><span aria-hidden="true">/</span><strong>{destinations.find(item => item.id === page)?.label ?? 'Page unavailable'}</strong></div><div className="fiq-topbar-meta"><span className="fiq-badge">RESEARCH ONLY</span><span className="fiq-api" role="status"><span className={`fiq-dot ${health === 'connected' ? '' : 'muted'}`} />API {health}</span></div></header>
      <main id="main-content" tabIndex={-1}>{children}</main>
      <footer className="fiq-app-footer"><span>FreightIQ / Research analytics</span><span>Synthetic research · No operational admission</span></footer>
    </div>
  </div>
}
