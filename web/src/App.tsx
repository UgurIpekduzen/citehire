import { Navigate, Route, Routes } from 'react-router'
import { Layout } from './components/Layout'
import { Approvals } from './pages/Approvals'
import { Interviews } from './pages/Interviews'
import { Candidate } from './pages/Candidate'
import { Job } from './pages/Job'
import { Pool } from './pages/Pool'
import { Shortlist } from './pages/Shortlist'
import { Status } from './pages/Status'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Job />} />
        <Route path="pool" element={<Pool />} />
        {/* The job screen used to live here; an old link still lands on it. */}
        <Route path="job" element={<Navigate to="/" replace />} />
        <Route path="shortlist" element={<Shortlist />} />
        <Route path="candidate/:pseudonym" element={<Candidate />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="interviews" element={<Interviews />} />
        <Route path="status" element={<Status />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
