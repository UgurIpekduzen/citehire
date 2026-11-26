// The form that confirms an uncertain CV: a person who has the file types
// the candidate's name (and e-mail, phone). It needs the API key, and it
// shows nothing the server already holds.
import { useState } from 'react'
import { NO_IDENTITY, type IdentityInput } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { IdentityFields } from './IdentityFields'
import { TokenGate } from './TokenGate'

export function ConfirmIdentity({
  pseudonym,
  onConfirm,
  onClose,
}: {
  pseudonym: string
  onConfirm: (identity: IdentityInput) => Promise<void>
  onClose: () => void
}) {
  const { t } = useI18n()
  const { hasToken } = useAuth()
  const [identity, setIdentity] = useState<IdentityInput>(NO_IDENTITY)
  const [busy, setBusy] = useState(false)
  if (!hasToken) return <TokenGate message={null} />
  const title = t('pool.identity.confirmTitle', { pseudonym })
  return (
    <form
      className="card stack"
      aria-label={title}
      onSubmit={(event) => {
        event.preventDefault()
        if (identity.name.trim() === '') return
        setBusy(true)
        void onConfirm(identity).finally(() => setBusy(false))
      }}
    >
      <h2 className="h2">{title}</h2>
      <p className="muted small">{t('pool.identity.confirmHint')}</p>
      <IdentityFields value={identity} onChange={setIdentity} disabled={busy} focusName />
      <div className="row">
        <button type="submit" className="btn primary compact" disabled={busy || !identity.name.trim()}>
          {t('pool.identity.confirm')}
        </button>
        <button type="button" className="btn ghost compact" onClick={onClose}>
          {t('pool.identity.cancel')}
        </button>
      </div>
    </form>
  )
}
