import { Navigate, Route, Routes } from 'react-router-dom'
import { Shell } from './components/Shell'
import { LivePage } from './pages/Live'
import { PatternsPage } from './pages/Patterns'
import { ReportPage } from './pages/Report'
import { RoomsPage } from './pages/Rooms'

export default function App() {
  return (
    <Shell>
      <Routes>
        <Route path="/" element={<LivePage />} />
        <Route path="/rooms" element={<RoomsPage />} />
        <Route path="/patterns" element={<PatternsPage />} />
        <Route path="/report" element={<ReportPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Shell>
  )
}
