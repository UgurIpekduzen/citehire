// The window that confirms a CV's identity: a person who has the file types
// the candidate's name (and e-mail, phone). It is offered for an uncertain
// CV and for a guessed one (a guess may be a job title). It needs the API
// key, and it shows nothing the server already holds. Confirming cuts the
// typed values out of the kept text, so the server drops the judgements
// made from the text before.
import { useId, useState } from 'react'
import { NO_IDENTITY, type IdentityInput } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { IdentityFields } from './IdentityFields'
import { Modal } from './Modal'
import { TokenGate } from './TokenGate'

export function ConfirmIdentity({
  pseudonym,
  onConfirm,
  onClose,
}: {
  pseudonym: string
  // Resolves to the reason of a failure, or null when it was taken.
  onConfirm: (identity: IdentityInput) => Promise<string | null>
  onClose: () => void
}) {
  const { t } = useI18n()
  const { hasToken } = useAuth()
  const titleId = useId()
  const [identity, setIdentity] = useState<IdentityInput>(NO_IDENTITY)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const title = t('pool.identity.confirmTitle', { pseudonym })
  return (
    <Modal labelledBy={titleId} onClose={busy ? null : onClose} variant="small">
      <h2 id={titleId} className="h2">
        {title}
      </h2>
      {!hasToken ? (
        <>
          <TokenGate message={null} />
          <div className="row end">
            <button type="button" className="btn ghost compact" onClick={onClose}>
              {t('pool.identity.cancel')}
            </button>
          </div>
        </>
      ) : (
        <form
          className="stack"
          aria-label={title}
          onSubmit={(event) => {
            event.preventDefault()
            if (identity.name.trim() === '') return
            setBusy(true)
            setError(null)
            void onConfirm(identity).then((reason) => {
              setBusy(false)
              setError(reason)
            })
          }}
        >
          <p className="muted small">{t('pool.identity.confirmHint')}</p>
          <IdentityFields value={identity} onChange={setIdentity} disabled={busy} focusName />
          {error && (
            <p className="notice bad" role="alert">
              {error}
            </p>
          )}
          <div className="row end">
            <button type="button" className="btn ghost compact" disabled={busy} onClick={onClose}>
              {t('pool.identity.cancel')}
            </button>
            <button
              type="submit"
              className="btn primary compact"
              disabled={busy || !identity.name.trim()}
            >
              {t('pool.identity.confirm')}
            </button>
          </div>
        </form>
      )}
    </Modal>
  )
}
