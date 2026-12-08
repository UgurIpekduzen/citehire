// The optional name tagger on the System page: a second filter that looks for
// names and addresses the rules missed. It is installed and switched on here.
// The install is large, so it is confirmed first, and while the tagger is on
// and does not answer the block says that CVs are refused.
import { useCallback, useEffect, useState } from 'react'
import { ApiError, type Api, type TaggerState } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { ConfirmDialog } from './ConfirmDialog'
import { Switch } from './Switch'
import { InfoTip } from './InfoTip'

const POLL_MS = 3000

function chip(state: TaggerState): { tone: string; text: TextKey } {
  if (state.install === 'installing') return { tone: 'neutral', text: 'status.tagger.installing' }
  if (state.server === 'running') return { tone: 'ok', text: 'status.tagger.on' }
  if (state.server === 'starting') return { tone: 'neutral', text: 'status.tagger.starting' }
  if (state.server === 'stopped') return { tone: 'bad', text: 'status.tagger.stopped' }
  if (state.install === 'installed') return { tone: 'neutral', text: 'status.tagger.off' }
  return { tone: 'neutral', text: 'status.tagger.missing' }
}

export function TaggerSetup({ api }: { api: Api }) {
  const { t, number } = useI18n()
  const { hasToken, forget } = useAuth()
  const [state, setState] = useState<TaggerState | null>(null)
  const [asking, setAsking] = useState(false)
  const [failed, setFailed] = useState(false)

  const take = useCallback((next: TaggerState) => {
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
    // An application without the setup answers 404: the block stays away.
    if (hasToken) api.readTagger().then(take).catch(() => setState(null))
  }, [api, hasToken, take])

  const moving = state !== null && (state.install === 'installing' || state.server === 'starting')
  useEffect(() => {
    if (!moving) return
    const timer = setInterval(() => void api.readTagger().then(take).catch(refuse), POLL_MS)
    return () => clearInterval(timer)
  }, [api, moving, take, refuse])

  if (!hasToken || state === null) return null

  const mark = chip(state)
  const step = state.step === null ? 0 : state.steps.indexOf(state.step) + 1
  const canInstall = state.install === 'missing' || state.install === 'failed'

  function install() {
    setAsking(false)
    api.installTagger().then(take).catch(refuse)
  }

  function turn(enabled: boolean) {
    api.switchTagger(enabled).then(take).catch(refuse)
  }

  return (
    <section className="card stack" aria-labelledby="tagger-title">
      <div className="cloud-head tip-anchor">
        <h2 id="tagger-title" className="h2">
          {t('status.tagger.title')}
        </h2>
        <InfoTip label={t('status.tagger.title')}>{t('status.tagger.text')}</InfoTip>
        <span className={`chip ${mark.tone}`}>{t(mark.text)}</span>
        {(state.install === 'installed' || state.enabled) && (
          <Switch
            label={t('status.tagger.title')}
            checked={state.enabled}
            disabled={state.fixed}
            onChange={turn}
          />
        )}
      </div>
      <p className="muted small">{t('status.tagger.applies')}</p>
      {state.install === 'installing' && state.step !== null && (
        <div className="model-pull" role="status">
          <progress aria-label={t('status.tagger.installing')} />
          <span className="small">
            {t('status.tagger.step', {
              at: number(step),
              of: number(state.steps.length),
              name: t(`status.tagger.step.${state.step}`),
            })}
          </span>
        </div>
      )}
      {state.install === 'failed' && state.failure !== null && (
        <p className="notice bad" role="alert">
          {t(`status.tagger.failure.${state.failure}`)}
        </p>
      )}
      {state.server === 'stopped' && (
        <p className="notice bad" role="alert">
          {t('status.tagger.refusing')}
        </p>
      )}
      {state.server === 'starting' && (
        <p className="small muted" role="status">
          {t('status.tagger.wait')}
        </p>
      )}
      {state.fixed && <p className="small muted">{t('status.tagger.fixed')}</p>}
      {failed && (
        <p className="notice bad" role="alert">
          {t('status.tagger.failed')}
        </p>
      )}
      <div className="row">
        {canInstall && (
          <button type="button" className="btn ghost compact" onClick={() => setAsking(true)}>
            {t(state.install === 'failed' ? 'status.tagger.again' : 'status.tagger.install')}
          </button>
        )}
        {state.install === 'installed' && state.server === 'stopped' && (
          <button type="button" className="btn primary compact" onClick={() => turn(true)}>
            {t('status.tagger.restart')}
          </button>
        )}
      </div>
      {asking && (
        <ConfirmDialog
          title={t('status.tagger.question')}
          text={t('status.tagger.size')}
          confirm={t('status.tagger.confirm')}
          cancel={t('status.tagger.cancel')}
          tone="primary"
          onConfirm={install}
          onClose={() => setAsking(false)}
        />
      )}
    </section>
  )
}
