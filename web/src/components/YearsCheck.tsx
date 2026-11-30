import { useState } from 'react'
import { ApiError, type Api } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { APPROVER_KEY, storedApprover } from '../lib/approver'
import { TokenGate } from './TokenGate'

// A person's answer about one requirement of years that the program could
// not settle: "met" confirms it, "partial" lowers it. It needs the API key
// and the person's name, as an approval does, and no model is asked.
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
  const [name, setName] = useState(storedApprover)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  if (!hasToken) return <TokenGate message={null} />

  async function answer(choice: 'met' | 'partial') {
    if (name.trim() === '') {
      setProblem(t('candidate.check.needsName'))
      return
    }
    setBusy(true)
    setProblem(null)
    try {
      window.sessionStorage.setItem(APPROVER_KEY, name)
    } catch {
      // The name is only remembered for convenience.
    }
    try {
      await api.checkYears(postingId, pseudonym, { skill, choice, decided_by: name.trim() })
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
      <label className="visually-hidden" htmlFor={`check-${skill}`}>
        {t('candidate.check.name')}
      </label>
      <input
        className="text-input"
        maxLength={100}
        id={`check-${skill}`}
        value={name}
        placeholder={t('candidate.check.name')}
        onChange={(event) => setName(event.target.value)}
      />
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
          {problem}
        </p>
      )}
    </div>
  )
}
