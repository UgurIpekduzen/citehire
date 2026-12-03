// The window that sets a candidate aside for the job: no invitation now,
// kept for later. It says that nothing goes to the candidate and that it
// can be taken back, takes an optional note and is made in the name of the
// person picked in the top bar, from the team list. The server checks the
// name against the list and scans the note for identity.
import { useId, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, type Api } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { useTeam } from '../team/context'
import { Modal } from './Modal'
import { TokenGate } from './TokenGate'

// The API refuses a longer note (ReserveIn.note in schemas.py).
const MAX_NOTE = 300

export function ReserveDialog({
  api,
  postingId,
  pseudonym,
  onReserved,
  onClose,
}: {
  api: Api
  postingId: string
  pseudonym: string
  onReserved: () => void
  onClose: () => void
}) {
  const { t } = useI18n()
  const { hasToken, forget } = useAuth()
  const { me } = useTeam()
  const titleId = useId()
  const noteId = useId()
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function reserve() {
    if (me === null) return
    setBusy(true)
    setError(null)
    try {
      await api.putReserve(postingId, pseudonym, me.name, note.trim())
      onReserved()
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 401) forget()
      const detail = caught instanceof Error ? caught.message : String(caught)
      setError(t('common.error.server', { detail: shownDetail(detail, t) }))
      setBusy(false)
    }
  }

  return (
    <Modal labelledBy={titleId} onClose={busy ? null : onClose} variant="small">
      <h2 id={titleId} className="h2">
        {t('candidate.reserve.title', { pseudonym })}
      </h2>
      <p className="small">{t('candidate.reserve.text')}</p>
      <label className="stack tight" htmlFor={noteId}>
        <span>{t('candidate.reserve.note')}</span>
        <textarea
          id={noteId}
          rows={3}
          maxLength={MAX_NOTE}
          value={note}
          placeholder={t('candidate.reserve.placeholder')}
          disabled={busy}
          onChange={(event) => setNote(event.target.value)}
        />
      </label>
      {!hasToken ? (
        <TokenGate message={null} />
      ) : me === null ? (
        <p className="notice bad">
          {t('candidate.reserve.noName')} <Link to="/status#team">{t('pool.erase.team')}</Link>
        </p>
      ) : (
        <p className="muted small">{t('candidate.reserve.as', { name: me.name })}</p>
      )}
      {error && (
        <p className="notice bad" role="alert">
          {error}
        </p>
      )}
      <div className="row end">
        <button type="button" className="btn ghost compact" disabled={busy} onClick={onClose}>
          {t('candidate.reserve.cancel')}
        </button>
        <button
          type="button"
          className="btn primary compact"
          disabled={busy || me === null || !hasToken}
          onClick={() => void reserve()}
        >
          {t('candidate.reserve.confirm')}
        </button>
      </div>
    </Modal>
  )
}
