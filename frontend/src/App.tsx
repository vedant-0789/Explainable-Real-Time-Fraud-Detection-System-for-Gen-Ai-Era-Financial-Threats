import { Navigate, Route, BrowserRouter as Router, Routes } from 'react-router-dom'
import { ErrorBoundary } from './components/ErrorBoundary'
import { useLocation } from 'react-router-dom'
import { Shell } from './components/Shell'
import { getUser } from './lib/api'
import { CaseDetail } from './pages/CaseDetail'
import { CallShield } from './pages/CallShield'
import { Console } from './pages/Console'
import { Landing } from './pages/Landing'
import { Login } from './pages/Login'
import { PhoneView } from './pages/PhoneView'
import { Queue } from './pages/Queue'
import { Research } from './pages/Research'
import { Simulator } from './pages/Simulator'

/** Client-side gating is convenience only: every protected endpoint checks the
 *  role server-side, which is the part that matters. The v0 prototype did the
 *  opposite and gated nothing but the UI. */
function RequireAnalyst({ children }: { children: React.ReactNode }) {
  return getUser() ? <>{children}</> : <Navigate to="/login" replace />
}

export function App() {
  return (
    <Router>
      <AppShell />
    </Router>
  )
}

/** Inside the router, so it can ask which route is showing. */
function AppShell() {
  // The landing page runs full-width sections; every other screen keeps the
  // shared gutter.
  const bleed = useLocation().pathname === '/'
  return (
      <Shell bleed={bleed}>
        <ErrorBoundary>
          <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<Login />} />
          <Route path="/simulator" element={<Simulator />} />
          <Route path="/shield" element={<CallShield />} />
          <Route path="/phone" element={<PhoneView />} />
          <Route path="/research" element={<Research />} />
          <Route
            path="/console"
            element={
              <RequireAnalyst>
                <Console />
              </RequireAnalyst>
            }
          />
          <Route
            path="/queue"
            element={
              <RequireAnalyst>
                <Queue />
              </RequireAnalyst>
            }
          />
          <Route
            path="/case/:paymentId"
            element={
              <RequireAnalyst>
                <CaseDetail />
              </RequireAnalyst>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </ErrorBoundary>
      </Shell>
  )
}
