import { Navigate, Route, Routes } from 'react-router'
import { Layout } from './components/Layout'
import { useI18n } from './i18n/context'
import { Candidate } from './pages/Candidate'
import { Job } from './pages/Job'
import { NotBuilt } from './pages/NotBuilt'
import { Pool } from './pages/Pool'
import { Shortlist } from './pages/Shortlist'

export default function App() {
  const { t } = useI18n()
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Pool />} />
        <Route path="job" element={<Job />} />
        <Route path="shortlist" element={<Shortlist />} />
        <Route path="candidate/:pseudonym" element={<Candidate />} />
        <Route
          path="approvals"
          element={<NotBuilt title={t('common.nav.approvals')} task={201} />}
        />
        <Route
          path="status"
          element={<NotBuilt title={t('common.nav.status')} task={202} />}
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
