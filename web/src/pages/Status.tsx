import { useEffect, useState } from 'react'
import type { Api, Health, HealthComponent } from '../api/client'
import { useApi } from '../api/context'
import { TeamPanel } from '../components/TeamPanel'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'

// How often the page asks again, in seconds.
export const REFRESH_SECONDS = 30

// The technology behind each part: names of products, not translated.
const TECH: Record<string, string> = {
  api: 'FastAPI',
  model: 'Ollama',
  ocr: 'DeepSeek-OCR',
  profiles: 'SQLCipher',
  identity: 'SQLCipher',
  tools: 'MCP · stdio',
  mail: 'SMTP · MailDev',
  traces: 'Phoenix',
}

interface Loaded {
  health: Health
  ms: number
}

const ICONS = {
  ok: '✓',
  warn: '!',
} as const

export function Status({ api: given }: { api?: Api }) {
  const { t, lang, number } = useI18n()
  const injected = useApi()
  const api = given ?? injected
  const [tick, setTick] = useState(0)
  const [state, setState] = useState<Loaded | 'unreachable' | null>(null)
  const [checking, setChecking] = useState(false)

  useEffect(() => {
    let current = true
    const started = performance.now()
    api
      .readHealth()
      .then((health) => {
        if (!current) return
        setState({ health, ms: Math.round(performance.now() - started) })
        setChecking(false)
      })
      .catch(() => {
        if (!current) return
        setState('unreachable')
        setChecking(false)
      })
    return () => {
      current = false
    }
  }, [api, tick])

  // Ask again at a fixed pace, but not while the tab is hidden.
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!document.hidden) setTick((n) => n + 1)
    }, REFRESH_SECONDS * 1000)
    return () => window.clearInterval(timer)
  }, [])

  function refresh() {
    setChecking(true)
    setTick((n) => n + 1)
  }

  const health = state !== null && state !== 'unreachable' ? state.health : null
  const ms = state !== null && state !== 'unreachable' ? state.ms : 0

  function name(component: HealthComponent): string {
    return t(`status.c.${component.id}` as TextKey)
  }

  function chip(component: HealthComponent) {
    if (component.status === 'ok') {
      return (
        <span className="chip ok">
          <span aria-hidden="true">{ICONS.ok}</span>
          {t('status.s.ok')}
        </span>
      )
    }
    if (component.status === 'locked') {
      return (
        <span className="chip locked">
          <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
            <rect x="4" y="11" width="16" height="10" rx="2" />
            <path d="M8 11V7a4 4 0 0 1 8 0v4" />
          </svg>
          {t('status.s.locked')}
        </span>
      )
    }
    return component.kind === 'core' ? (
      <span className="chip bad">
        <span aria-hidden="true">{ICONS.warn}</span>
        {t('status.s.down')}
      </span>
    ) : (
      <span className="chip warn">
        <span aria-hidden="true">{ICONS.warn}</span>
        {t('status.s.noAnswer')}
      </span>
    )
  }

  function detail(component: HealthComponent): string {
    const f = component.facts
    const seconds = component.seconds === null ? 0 : Math.round(component.seconds * 1000)
    switch (component.id) {
      case 'api':
        return t('status.d.api', { ms: number(ms) })
      case 'model':
        if (component.status === 'ok' && f.loaded) {
          return t('status.d.model.ok', {
            name: String(f.name),
            context: number(Number(f.context ?? 0)),
            vram: `${number(Math.round((Number(f.vram_mib ?? 0) / 1024) * 10) / 10)} GB`,
          })
        }
        if (component.status === 'ok') return t('status.d.model.idle', { name: String(f.name) })
        return f.pulled === false
          ? t('status.d.model.missing', { name: String(f.name) })
          : t('status.d.model.down')
      case 'ocr':
        if (component.status === 'ok') return t('status.d.ocr.ok', { name: String(f.name) })
        return f.pulled === false
          ? t('status.d.ocr.missing', { name: String(f.name) })
          : t('status.d.ocr.down')
      case 'profiles':
        return component.status === 'ok'
          ? t('status.d.profiles.ok', { postings: number(Number(f.postings)), cvs: number(Number(f.cvs)) })
          : t('status.d.profiles.down')
      case 'identity':
        return component.status === 'down'
          ? t('status.d.identity.down')
          : t('status.d.identity.ok', { records: number(Number(f.records)) })
      case 'tools':
        return component.status === 'ok'
          ? t('status.d.tools.ok', { tools: number(Number(f.tools)) })
          : t('status.d.tools.down')
      case 'mail':
        if (component.status === 'down') return t('status.d.mail.down')
        return f.web === false ? t('status.d.mail.noWeb') : t('status.d.mail.ok', { ms: number(seconds) })
      default:
        return component.status === 'ok'
          ? t('status.d.traces.ok', { ms: number(seconds) })
          : t('status.d.traces.down')
    }
  }

  function card(component: HealthComponent) {
    return (
      <article key={component.id} className="card stack tight-card" aria-label={name(component)}>
        <div className="row between top">
          <div className="stack tight">
            <span className="strong big-name">{name(component)}</span>
            <span className="mono small muted">{TECH[component.id] ?? component.id}</span>
          </div>
          {chip(component)}
        </div>
        <p className="small detail">{detail(component)}</p>
        {component.kind === 'optional' && component.status === 'down' && (
          <button type="button" className="btn ghost compact self-start" onClick={refresh} disabled={checking}>
            {t('status.retry')}
          </button>
        )}
      </article>
    )
  }

  const core = health?.components.filter((c) => c.kind === 'core') ?? []
  const optional = health?.components.filter((c) => c.kind === 'optional') ?? []
  const coreDown = core.filter((c) => c.status === 'down')
  const time = new Intl.DateTimeFormat(lang, {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })

  const banner =
    state === 'unreachable'
      ? { tone: 'warn-note', title: 'status.banner.unreachable.title', text: 'status.banner.unreachable.text' }
      : health === null
        ? null
        : health.status === 'ok'
          ? { tone: 'ok-note', title: 'status.banner.ok.title', text: 'status.banner.ok.text' }
          : health.status === 'degraded'
            ? { tone: 'warn-note', title: 'status.banner.degraded.title', text: 'status.banner.degraded.text' }
            : { tone: 'bad-note', title: 'status.banner.down.title', text: 'status.banner.down.text' }

  return (
    <div className="stack-lg">
      <div className="stack">
        {health && (
          <span className={health.mode.data === 'invalid' ? 'chip warn self-start' : 'chip neutral self-start'}>
            {t(`status.mode.${health.mode.data}` as TextKey)}
          </span>
        )}
        <h1 className="h1">{t('status.title')}</h1>
        <p className="lead">{t('status.intro')}</p>
      </div>

      {banner === null ? (
        <p className="muted" role="status">
          {t('status.loading')}
        </p>
      ) : (
        <section role="status" className={`banner ${banner.tone}`}>
          <div className="stack tight">
            <strong>{t(banner.title as TextKey)}</strong>
            <span>
              {t(banner.text as TextKey, { names: coreDown.map(name).join(', ') })}
            </span>
            {health && (
              <span className="mono small">
                {t('status.banner.checked', {
                  time: time.format(new Date(health.checked_at)),
                  seconds: number(REFRESH_SECONDS),
                })}
              </span>
            )}
          </div>
          <button type="button" className="btn ghost" onClick={refresh} disabled={checking}>
            {checking ? t('status.checking') : t('status.check')}
          </button>
        </section>
      )}

      {health && (
        <div className="split">
          <div className="grow stack-lg">
            <div className="stack">
              <span className="label">{t('status.core')}</span>
              <div className="cards">{core.map(card)}</div>
            </div>
            <div className="stack">
              <span className="label">{t('status.optional')}</span>
              <div className="cards">{optional.map(card)}</div>
            </div>
          </div>

          <aside className="side stack-lg">
            <section className="card stack" aria-labelledby="startup-title">
              <h2 id="startup-title" className="h2">
                {t('status.startup.title')}
              </h2>
              <ul className="checks">
                {health.startup.map((check) => (
                  <li key={check.id}>
                    <span className="stack tight">
                      <span>{t(`status.startup.${check.id}` as TextKey)}</span>
                      <span className="mono small muted" lang="en" translate="no">
                        {check.detail}
                      </span>
                    </span>
                    {check.ok === null ? (
                      <span className="chip neutral">{t('status.startup.unknown')}</span>
                    ) : check.ok ? (
                      <span className="chip ok">
                        <span aria-hidden="true">{ICONS.ok}</span>
                        {t('status.startup.pass')}
                      </span>
                    ) : (
                      <span className="chip bad">
                        <span aria-hidden="true">{ICONS.warn}</span>
                        {t('status.startup.fail')}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
              <span className="muted small">{t('status.startup.note')}</span>
            </section>

            <section className="card stack" aria-labelledby="run-title">
              <h2 id="run-title" className="h2">
                {t('status.run.title')}
              </h2>
              <span className="small">{t(`status.run.${health.mode.data}` as TextKey)}</span>
              {health.mode.cloud_paused && (
                <span className="small strong">{t('status.run.paused')}</span>
              )}
            </section>
          </aside>
        </div>
      )}

      <TeamPanel api={api} />
    </div>
  )
}
