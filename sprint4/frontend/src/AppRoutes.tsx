import { Suspense, lazy } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import { Anchor } from 'lucide-react'
import { LandingPage } from './pages/LandingPage'

const ExecutiveOverview = lazy(() => import('./dashboards/ExecutiveOverview').then((module) => ({ default: module.ExecutiveOverview })))
const FreightForecasting = lazy(() => import('./dashboards/FreightForecasting').then((module) => ({ default: module.FreightForecasting })))
const VesselOptimization = lazy(() => import('./dashboards/VesselOptimization').then((module) => ({ default: module.VesselOptimization })))
const SystemMonitoring = lazy(() => import('./dashboards/SystemMonitoring').then((module) => ({ default: module.SystemMonitoring })))

export function AppRoutes() {
  return (
    <div className="app-shell">
      <header className="topbar">
        <Link className="brand" to="/" aria-label="FreightIQ home">
          <span className="brand-mark"><Anchor size={20} aria-hidden="true" /></span>
          <span>FreightIQ <small>SPRINT 4</small></span>
        </Link>
        <span className="topbar-note">Application foundation</span>
      </header>
      <Suspense fallback={<main className="page" role="status">Loading dashboard…</main>}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/executive-overview" element={<ExecutiveOverview />} />
          <Route path="/freight-forecasting" element={<FreightForecasting />} />
          <Route path="/vessel-optimization" element={<VesselOptimization />} />
          <Route path="/system-monitoring" element={<SystemMonitoring />} />
          <Route path="*" element={<main className="page"><h1>Page not found</h1><Link to="/">Return home</Link></main>} />
        </Routes>
      </Suspense>
    </div>
  )
}
