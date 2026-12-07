// The choice to read job postings with a cloud model, on the System page:
// off in a new installation, turned on by a person who gives a key of their
// own. The block says what leaves the machine before it can be turned on.
// The key is typed here, sent once and never shown again.
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ApiError, type Api, type CloudState } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'

export function CloudReading({ api }: { api: Api }) {
  const { t } = useI18n()
  const { hasToken, forget } = useAuth()
  const [state, setState] = useState<CloudState | null>(null)
  const [key, setKey] = useState('')
  const [failed, setFailed] = useState(false)

  const take = useCallback((next: CloudState) => {
    setState(next)
    setFailed(false)
  }, [])

  const refuse = useCallback(
    (error: unknown) => {
      if (error instanceof ApiError && error.status === 401) forget()
      setFailed(true)
    },
    [forget],
  )

  useEffect(() => {
    // An application without the choice answers 404: the block stays away.
    if (hasToken) api.readCloud().then(take).catch(() => setState(null))
  }, [api, hasToken, take])

  // The team panel above shows the key gate; this block waits for the key.
  if (!hasToken || state === null) return null

  function saveKey(event: FormEvent) {
    event.preventDefault()
    api
      .saveCloud({ key: key.trim() })
      .then((next) => {
        take(next)
        setKey('')
      })
      .catch(refuse)
  }

  return (
    <section className="card stack" aria-labelledby="cloud-title">
      <div className="cloud-head">
        <h2 id="cloud-title" className="h2">
          {t('status.cloud.title')}
        </h2>
        <span className={state.enabled ? 'chip warn' : 'chip neutral'}>
          {t(state.enabled ? 'status.cloud.on' : 'status.cloud.off')}
        </span>
      </div>
      <p className="muted small">{t('status.cloud.text', { model: state.model })}</p>
      <p className="muted small">{t('status.cloud.warn')}</p>
      {state.paused && (
        <p className="small muted" role="status">
          {t('status.cloud.paused')}
        </p>
      )}
      {failed && (
        <p className="notice bad" role="alert">
          {t('status.cloud.failed')}
        </p>
      )}
      <form className="cloud-key" onSubmit={saveKey}>
        <label className="field">
          <span className="field-label">{t('status.cloud.key')}</span>
          <input
            className="text-input"
            type="password"
            autoComplete="off"
            value={key}
            placeholder={state.has_key ? t('status.cloud.key.kept') : ''}
            onChange={(event) => setKey(event.target.value)}
          />
        </label>
        <button type="submit" className="btn ghost compact" disabled={key.trim().length < 20}>
          {t('status.cloud.key.save')}
        </button>
      </form>
      <div className="row">
        <button
          type="button"
          className="btn ghost compact"
          disabled={!state.has_key}
          onClick={() => void api.saveCloud({ enabled: !state.enabled }).then(take).catch(refuse)}
        >
          {t(state.enabled ? 'status.cloud.turnOff' : 'status.cloud.turnOn')}
        </button>
        {state.has_key && (
          <button
            type="button"
            className="btn ghost compact"
            onClick={() => void api.forgetCloudKey().then(take).catch(refuse)}
          >
            {t('status.cloud.key.forget')}
          </button>
        )}
      </div>
    </section>
  )
}
