// The window that asks before a candidate is erased. It says what goes for
// good, and in which role: the one of the tab. Only the recruiter is offered
// an erasure; nothing is typed here, and the server checks the role again.
import { useId, useState } from 'react'
import { ApiError, type Api } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { actorName } from '../lib/actor'
import { useRole } from '../role/context'
import { Modal } from './Modal'
import { TokenGate } from './TokenGate'

export function EraseDialog({
  api,
  pseudonym,
  onErased,
  onClose,
}: {
  api: Api
  pseudonym: string
  onErased: (pseudonym: string) => void
  onClose: () => void
}) {
  const { t } = useI18n()
  const { hasToken, forget } = useAuth()
  const { role } = useRole()
  const titleId = useId()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function erase() {
    if (role === null) return
    setBusy(true)
    setError(null)
    try {
      await api.eraseCv(pseudonym, role)
      onErased(pseudonym)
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
        {t('pool.erase.title', { pseudonym })}
      </h2>
      <p className="small">{t('pool.erase.text')}</p>
      {!hasToken ? (
        <TokenGate message={null} />
      ) : (
        role !== null && (
          <p className="small">
            <strong>{t('pool.erase.as', { name: actorName(t, role) })}</strong>
          </p>
        )
      )}
      {error && (
        <p className="notice bad" role="alert">
          {error}
        </p>
      )}
      <div className="row end">
        <button
          type="button"
          className="btn ghost compact"
          data-autofocus
          disabled={busy}
          onClick={onClose}
        >
          {t('pool.erase.cancel')}
        </button>
        <button
          type="button"
          className="btn danger compact"
          disabled={busy || role === null || !hasToken}
          onClick={() => void erase()}
        >
          {t('pool.erase.confirm')}
        </button>
      </div>
    </Modal>
  )
}
