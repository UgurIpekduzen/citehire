// The choice to read job postings with a cloud model, on the System page:
// off in a new installation, turned on by a person who gives a key of their
// own. The block says what leaves the machine before it can be turned on.
// The key is typed here, sent once and never shown again.
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ApiError, type Api, type CloudState } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { ConfirmDialog } from './ConfirmDialog'
import { Switch } from './Switch'
import { InfoTip } from './InfoTip'

export function CloudReading({ api }: { api: Api }) {
  const { t } = useI18n()
  const { hasToken, forget } = useAuth()
  const [state, setState] = useState<CloudState | null>(null)
  const [key, setKey] = useState('')
  const [failed, setFailed] = useState(false)
  // A kept key is a line with two actions; the box shows when there is no
  // key or a person asked to change it.
  const [changing, setChanging] = useState(false)
  const [erasing, setErasing] = useState(false)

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
        setChanging(false)
      })
      .catch(refuse)
  }

  return (
    <section className="card stack" aria-labelledby="cloud-title">
      <div className="cloud-head tip-anchor">
        <h2 id="cloud-title" className="h2">
          {t('status.cloud.title')}
        </h2>
        <InfoTip label={t('status.cloud.title')}>
          {t('status.cloud.text', { model: state.model })} {t('status.cloud.warn')}
        </InfoTip>
        <span className={state.enabled ? 'chip warn' : 'chip neutral'}>
          {t(state.enabled ? 'status.cloud.on' : 'status.cloud.off')}
        </span>
        <Switch
          label={t('status.cloud.title')}
          checked={state.enabled}
          disabled={!state.has_key}
          onChange={(enabled) => void api.saveCloud({ enabled }).then(take).catch(refuse)}
        />
      </div>
      <p className="muted small">{t('status.cloud.short')}</p>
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
      {state.has_key && !changing ? (
        <div className="row cloud-kept">
          <span className="small">{t('status.cloud.key.kept')}</span>
          <button type="button" className="btn ghost small" onClick={() => setChanging(true)}>
            {t('status.cloud.key.change')}
          </button>
          <button type="button" className="btn ghost small" onClick={() => setErasing(true)}>
            {t('status.cloud.key.forget')}
          </button>
        </div>
      ) : (
        <form className="cloud-key" onSubmit={saveKey}>
          <label className="field">
            <span className="field-label">{t('status.cloud.key')}</span>
            <input
              className="text-input"
              type="password"
              autoComplete="off"
              value={key}
              onChange={(event) => setKey(event.target.value)}
            />
          </label>
          <button type="submit" className="btn ghost compact" disabled={key.trim().length < 20}>
            {t('status.cloud.key.save')}
          </button>
          {changing && (
            <button
              type="button"
              className="btn ghost compact"
              onClick={() => {
                setChanging(false)
                setKey('')
              }}
            >
              {t('status.cloud.key.keep')}
            </button>
          )}
        </form>
      )}
      {erasing && (
        <ConfirmDialog
          title={t('status.cloud.erase.title')}
          text={t('status.cloud.erase.text')}
          confirm={t('status.cloud.erase.confirm')}
          cancel={t('status.cloud.key.keep')}
          onConfirm={() => {
            setErasing(false)
            void api.forgetCloudKey().then(take).catch(refuse)
          }}
          onClose={() => setErasing(false)}
        />
      )}
    </section>
  )
}
