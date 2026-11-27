import { Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import Audit from './pages/Audit'
import Controls from './pages/Controls'
import Dashboard from './pages/Dashboard'
import Incidents from './pages/Incidents'
import Policies from './pages/Policies'
import Reviews from './pages/Reviews'
import SystemDetail from './pages/SystemDetail'
import Systems from './pages/Systems'

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/systems" element={<Systems />} />
        <Route path="/systems/:id" element={<SystemDetail />} />
        <Route path="/reviews" element={<Reviews />} />
        <Route path="/incidents" element={<Incidents />} />
        <Route path="/controls" element={<Controls />} />
        <Route path="/policies" element={<Policies />} />
        <Route path="/audit" element={<Audit />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  )
}
