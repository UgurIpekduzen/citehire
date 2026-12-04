import { useState } from 'react'
import { ApiError, type Api } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { useTeam } from '../team/context'
import { TokenGate } from './TokenGate'
import { Coded } from './Coded'

// A person's answer about one requirement of years that the program could
// not settle: "met" confirms it, "partial" lowers it. It needs the API key
// and a person of the team picked in the top bar, as an approval does, and
// no model is asked.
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
  const { me } = useTeam()
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  if (!hasToken) return <TokenGate message={null} />

  async function answer(choice: 'met' | 'partial') {
    if (me === null) {
      setProblem(t('candidate.check.needsName'))
      return
    }
    setBusy(true)
    setProblem(null)
    try {
      await api.checkYears(postingId, pseudonym, { skill, choice, decided_by: me.name })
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
        {me === null ? t('candidate.check.needsName') : t('candidate.check.as', { name: me.name })}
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
