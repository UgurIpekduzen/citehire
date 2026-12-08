import { useState } from 'react'
import { ApiError, type Api } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { actorName } from '../lib/actor'
import { shownDetail } from '../lib/detail'
import { useRole } from '../role/context'
import { TokenGate } from './TokenGate'
import { Coded } from './Coded'

// A person's answer about one requirement of years that the program could
// not settle: "met" confirms it, "partial" lowers it. It needs the API key,
// is kept with the role of the tab, and no model is asked.
export function YearsCheck({
  api,
  postingId,
  pseudonym,
  skill,
  onAnswered,
}: {
  api: Api
  postingId: string
  pseudonym: string
  skill: string
  onAnswered: () => void
}) {
  const { t } = useI18n()
  const { hasToken, forget } = useAuth()
  const { role } = useRole()
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  if (!hasToken) return <TokenGate message={null} />

  async function answer(choice: 'met' | 'partial') {
    if (role === null) return
    setBusy(true)
    setProblem(null)
    try {
      await api.checkYears(postingId, pseudonym, { skill, choice, decided_by: role })
      onAnswered()
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) forget()
      const detail = error instanceof Error ? error.message : String(error)
      setProblem(t('common.error.server', { detail: shownDetail(detail, t) }))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="stack tight">
      <span className="muted small">
        {role !== null && t('candidate.check.as', { name: actorName(t, role) })}
      </span>
      <div className="row" role="group" aria-label={t('candidate.check.group', { skill })}>
        <button type="button" className="btn ghost small" disabled={busy} onClick={() => answer('met')}>
          {t('candidate.check.met')}
        </button>
        <button type="button" className="btn ghost small" disabled={busy} onClick={() => answer('partial')}>
          {t('candidate.check.partial')}
        </button>
      </div>
      {problem && (
        <p className="notice bad small" role="alert">
          <Coded text={problem} />
        </p>
      )}
    </div>
  )
}
