import { useEffect, useState } from 'react'
import ExecutiveOverview from './dashboards/ExecutiveOverview/ExecutiveOverview'
import { ApplicationShell, destinations } from './layouts/ApplicationShell'
import './layouts/application-shell.css'

function currentPage() { return window.location.hash.replace(/^#\//, '') || 'executive-overview' }

export default function App() {
  const [page, setPage] = useState(currentPage)
  useEffect(() => {
    const onHashChange = () => setPage(currentPage())
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])
  useEffect(() => { window.scrollTo(0, 0); document.getElementById('main-content')?.focus({ preventScroll: true }) }, [page])
  return <ApplicationShell page={page}>{page === 'executive-overview' ? <ExecutiveOverview /> : <section className="fiq-handoff"><p className="fiq-eyebrow">DASHBOARD HANDOFF</p><h1>{destinations.find(item => item.id === page)?.label ?? 'Page unavailable'}</h1><p>{page === 'vessel-optimization' ? 'What-If scenario workspace' : 'This workspace'} is reserved for its dashboard implementation. No solver, forecast or monitoring workflow is implemented in this UI phase.</p><a className="fiq-button primary" href="#/executive-overview">← Return to Executive Overview</a></section>}</ApplicationShell>
}
