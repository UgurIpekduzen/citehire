// The window that asks before a candidate is erased. It says what goes for
// good, and in whose name: the person picked in the top bar, from the team
// list. With no one picked the erasure cannot be made; nothing is typed
// here. The server checks the name against the list again.
import { useId, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, type Api } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { useTeam } from '../team/context'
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
  const { me } = useTeam()
  const titleId = useId()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function erase() {
    if (me === null) return
    setBusy(true)
    setError(null)
    try {
      await api.eraseCv(pseudonym, me.name)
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
      ) : me === null ? (
        <p className="notice bad">
          {t('pool.erase.noName')}{' '}
          <Link to="/status#team">{t('pool.erase.team')}</Link>
        </p>
      ) : (
        <p className="small">
          <strong>{t('pool.erase.as', { name: me.name, role: me.role })}</strong>
        </p>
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
          disabled={busy || me === null || !hasToken}
          onClick={() => void erase()}
        >
          {t('pool.erase.confirm')}
        </button>
      </div>
    </Modal>
  )
}
