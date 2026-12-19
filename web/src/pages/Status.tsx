import { useEffect, useId, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'
import type { Api, AuditSummary, Health, HealthComponent, PullRole, Pulls, StartupCheck } from '../api/client'
import { useApi } from '../api/context'
import { useAuth } from '../auth/context'
import { AuditFindings } from '../components/AuditFindings'
import { CloudReading } from '../components/CloudReading'
import { TaggerSetup } from '../components/TaggerSetup'
import { Coded } from '../components/Coded'
import { ExtractionQuality } from '../components/ExtractionQuality'
import { ReadingSignals } from '../components/ReadingSignals'
import { ModelPull } from '../components/ModelPull'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'

// How often the page asks again, in seconds.
export const REFRESH_SECONDS = 30
// How often a running download of a model is read: often enough that the
// bar moves, seldom enough to cost nothing.
export const PULL_SECONDS = 2

// The technology behind each part: names of products, not translated.
// The parts that hold a model a person can download, with the role of its
// download.
const PULL_OF: Record<string, PullRole> = {
  model: 'model',
  ocr: 'ocr',
  retrieval: 'embedding',
}

// A download that has not ended: in line or running.
function isWaiting(pull: { state: string }): boolean {
  return pull.state === 'queued' || pull.state === 'pulling'
}

const TECH: Record<string, string> = {
  api: 'FastAPI',
  model: 'Ollama',
  ocr: 'DeepSeek-OCR',
  profiles: 'SQLCipher',
  identity: 'SQLCipher',
  tools: 'MCP · stdio',
  mail: 'SMTP · MailDev',
  traces: 'Phoenix',
  retrieval: 'ONNX · e5-small',
}

// The three parts of the page a person can fold. A healthy part is folded
// by default and a part with a problem shows that line folded too, so the
// page is short when all is well and nothing wrong hides (2026-12-04, on
// the sketches: a line a part, not a box a part). What a person opened is
// kept in this browser.
const FOLDS = ['core', 'optional', 'startup'] as const
type Fold = (typeof FOLDS)[number]
export const FOLD_KEY = 'citehire.status.open'

function readOpen(): Fold[] {
  try {
    const kept: unknown = JSON.parse(window.localStorage.getItem(FOLD_KEY) ?? '[]')
    return Array.isArray(kept) ? FOLDS.filter((fold) => kept.includes(fold)) : []
  } catch {
    return []
  }
}

// One part: a heading that opens and closes it, with what it holds said in
// a few words and a chip; under it its lines, or only the lines that need
// a look while it is folded.
// The arrow of a part that opens and closes: down when open, turned to the
// right by the stylesheet when closed.
function Chevron() {
  return (
    <svg
      className="fold-chev"
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M6 9l6 6 6-6" />
    </svg>
  )
}

function Part({
  title,
  summary,
  chips,
  open,
  onToggle,
  children,
}: {
  title: string
  summary: string
  chips: ReactNode
  open: boolean
  onToggle: () => void
  children: ReactNode
}) {
  const id = useId()
  return (
    <section className={open ? 'card fold' : 'card fold closed'} aria-labelledby={`${id}-name`}>
      <h2 className="fold-title">
        <button type="button" className="fold-head" aria-expanded={open} aria-controls={id} onClick={onToggle}>
          <Chevron />
          <span id={`${id}-name`} className="fold-name">
            {title}
          </span>
          <span className="fold-sum">{summary}</span>
          <span className="fold-chips">{chips}</span>
        </button>
      </h2>
      <div id={id} className="fold-body">
        {children}
      </div>
    </section>
  )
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
  // Said on the closed panel, so a running measure is not forgotten.
  const [measuring, setMeasuring] = useState(false)
  const { t, lang, number } = useI18n()
  const injected = useApi()
  const api = given ?? injected
  const [tick, setTick] = useState(0)
  const [state, setState] = useState<Loaded | 'unreachable' | null>(null)
  const [checking, setChecking] = useState(false)
  const [opened, setOpened] = useState<Fold[]>(readOpen)
  // The record check of the approvals; it needs the key, the health does
  // not. Without a key the identity card says only what it holds.
  const { hasToken } = useAuth()
  const [read, setAudit] = useState<AuditSummary | null>(null)
  // A check read under a key that was forgotten since is not shown.
  const audit = hasToken ? read : null
  const navigate = useNavigate()
  // The downloads of the two models; null until the server answered.
  const [pulls, setPulls] = useState<Pulls | null>(null)
  const pulling =
    pulls !== null && (['model', 'ocr', 'embedding'] as const).some((role) => isWaiting(pulls[role]))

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

  // The record check, read with the health. A failure leaves the card as
  // it was: the check is not a service, and the health says what is down.
  useEffect(() => {
    if (!hasToken) return
    let current = true
    api
      .readAudit()
      .then((summary) => current && setAudit(summary))
      .catch(() => current && setAudit(null))
    return () => {
      current = false
    }
  }, [api, hasToken, tick])

  // The downloads, read with the health: a download started at another
  // computer, or before the page was reloaded, shows here too.
  useEffect(() => {
    let current = true
    api
      .readPulls()
      .then((next) => current && setPulls(next))
      .catch(() => current && setPulls(null))
    return () => {
      current = false
    }
  }, [api, tick])

  // While a model downloads, its bar is read every few seconds; when the
  // last download ends, the health is read again, so the line says whether
  // the model is there now.
  useEffect(() => {
    if (!pulling) return
    const timer = window.setInterval(() => {
      api
        .readPulls()
        .then((next) => {
          setPulls(next)
          if ((['model', 'ocr', 'embedding'] as const).every((role) => !isWaiting(next[role]))) {
            setTick((n) => n + 1)
          }
        })
        .catch(() => undefined)
    }, PULL_SECONDS * 1000)
    return () => window.clearInterval(timer)
  }, [api, pulling])

  function startPull(role: PullRole) {
    api
      .startPull(role)
      .then((pull) => setPulls((old) => (old === null ? old : { ...old, [role]: pull })))
      .catch(() =>
        setPulls((old) => (old === null ? old : { ...old, [role]: { ...old[role], state: 'failed' } })),
      )
  }

  // Ask again at a fixed pace, but not while the tab is hidden.
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.hidden) return
      setTick((n) => n + 1)
    }, REFRESH_SECONDS * 1000)
    return () => window.clearInterval(timer)
  }, [])

  function toggle(fold: Fold) {
    const next = opened.includes(fold) ? opened.filter((f) => f !== fold) : [...opened, fold]
    setOpened(next)
    window.localStorage.setItem(FOLD_KEY, JSON.stringify(next))
  }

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
    // The identity store carries the record check of its openings: a
    // violation is drawn on its card, which stays where it is in the grid
    // (a card of its own stood alone in the last row, 2026-12-04).
    if (component.id === 'identity' && component.status !== 'down' && violations > 0) {
      return (
        <span className="chip bad">
          <span aria-hidden="true">{ICONS.warn}</span>
          {t('status.audit.chip', { count: number(violations) })}
        </span>
      )
    }
    if (component.status === 'ok') {
      return (
        <span className="chip ok">
          <span aria-hidden="true">{ICONS.ok}</span>
          {t('status.s.ok')}
        </span>
      )
    }
    if (component.status === 'locked') {
      // Locked is the wanted state of the identity store: drawn as healthy,
      // with its lock, not in the colour of a failure (2026-12-04).
      return (
        <span className="chip ok">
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
        if (component.status === 'down') return t('status.d.identity.down')
        return audit !== null && (audit.findings ?? []).length === 0 && audit.violations === 0
          ? t('status.d.identity.clean', { records: number(Number(f.records)), openings: number(audit.openings) })
          : t('status.d.identity.ok', { records: number(Number(f.records)) })
      case 'tools':
        return component.status === 'ok'
          ? t('status.d.tools.ok', { tools: number(Number(f.tools)) })
          : t('status.d.tools.down')
      case 'mail':
        if (component.status === 'down') return t('status.d.mail.down')
        return f.web === false ? t('status.d.mail.noWeb') : t('status.d.mail.ok', { ms: number(seconds) })
      case 'retrieval':
        if (component.status === 'ok') return t('status.d.retrieval.ok', { name: String(f.name) })
        return f.state === 'damaged' ? t('status.d.retrieval.damaged') : t('status.d.retrieval.missing')
      default:
        return component.status === 'ok'
          ? t('status.d.traces.ok', { ms: number(seconds) })
          : t('status.d.traces.down')
    }
  }

  // A start-up check in the page's language, from the values the server
  // sends with it; the server's English line when they are not known.
  function startupText(check: StartupCheck): string | null {
    const f = check.facts ?? {}
    const value = (key: string) => {
      const found = f[key]
      return typeof found === 'number' ? number(found) : String(found)
    }
    if (f.state === 'unreachable') return t('status.startup.d.unreachable')
    switch (check.id) {
      case 'ollama_version':
        if ('running' in f) return t('status.startup.d.version', { running: value('running'), pinned: value('pinned') })
        break
      case 'model_digest':
        if (f.state === 'matches') return t('status.startup.d.digest.matches')
        if (f.state === 'differs') return t('status.startup.d.digest.differs')
        if (f.state === 'unpinned') return t('status.startup.d.digest.unpinned')
        if (f.state === 'missing') return t('status.startup.d.digest.missing', { model: value('model') })
        break
      case 'context_window':
        if (f.state === 'not_loaded') return t('status.startup.d.window.notLoaded')
        if ('reported' in f) {
          return t('status.startup.d.window', { reported: value('reported'), configured: value('configured') })
        }
        break
      case 'retrieval_model':
        if (f.state === 'ready') return t('status.startup.d.retrieval.ready')
        if (f.state === 'missing') return t('status.startup.d.retrieval.missing')
        if (f.state === 'damaged') return t('status.startup.d.retrieval.damaged')
        break
      case 'data_mode':
        if (f.state === 'invalid') return t('status.startup.d.mode.invalid')
        if ('mode' in f) return value('mode')
        break
    }
    return null
  }

  // Whether a part of the system needs a look: down, or the identity store
  // with findings of the record audit.
  function needsLook(component: HealthComponent): boolean {
    if (component.status === 'down') return true
    return component.id === 'identity' && (audit?.findings ?? []).length > 0
  }

  function line(component: HealthComponent) {
    return (
      <li key={component.id}>
        <article className="fold-row" aria-label={name(component)}>
          <span className="strong">{name(component)}</span>
          <span className="mono small muted">{TECH[component.id] ?? component.id}</span>
          <span className="small fold-detail">
            <Coded text={detail(component)} />
          </span>
          {chip(component)}
          {component.id === 'identity' && audit !== null && (audit.findings ?? []).length > 0 && (
            <div className="fold-extra">
              <AuditFindings
                findings={audit.findings ?? []}
                onPick={(id) => void navigate(`/approvals?request=${id}`)}
              />
            </div>
          )}
          {PULL_OF[component.id] !== undefined && component.facts.pulled === false && (
            <div className="fold-extra">
              <ModelPull
                pull={pulls === null ? null : pulls[PULL_OF[component.id]]}
                canStart={hasToken}
                onStart={() => startPull(PULL_OF[component.id])}
              />
            </div>
          )}
          {component.kind === 'optional' && component.status === 'down' && PULL_OF[component.id] === undefined && (
            <div className="fold-extra">
              <button type="button" className="btn ghost compact" onClick={refresh} disabled={checking}>
                {t('status.retry')}
              </button>
            </div>
          )}
        </article>
      </li>
    )
  }

  function startupLine(check: StartupCheck) {
    const written = startupText(check)
    return (
      <li key={check.id} className="fold-row">
        <span className="strong">{t(`status.startup.${check.id}` as TextKey)}</span>
        {written === null ? (
          <span className="mono small muted fold-detail" lang="en" translate="no">
            {check.detail}
          </span>
        ) : (
          <span className="mono small muted fold-detail" translate="no">
            {written}
          </span>
        )}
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
    )
  }

  // A chip of a part's heading.
  function sumChip(tone: 'ok' | 'warn' | 'bad' | 'neutral', text: string) {
    return (
      <span className={`chip ${tone}`}>
        {tone !== 'neutral' && <span aria-hidden="true">{tone === 'ok' ? ICONS.ok : ICONS.warn}</span>}
        {text}
      </span>
    )
  }

  const core = health?.components.filter((c) => c.kind === 'core') ?? []
  const optional = health?.components.filter((c) => c.kind === 'optional') ?? []
  const coreDown = core.filter((c) => c.status === 'down')
  const violations = audit?.violations ?? 0
  const coreLook = core.filter(needsLook)
  const optionalLook = optional.filter(needsLook)
  const failed = health?.startup.filter((check) => check.ok === false) ?? []
  const passed = health?.startup.filter((check) => check.ok === true).length ?? 0
  const unknown = health?.startup.filter((check) => check.ok === null).length ?? 0
  const time = new Intl.DateTimeFormat(lang, {
    hour: '2-digit',
    hourCycle: 'h23',
    minute: '2-digit',
    second: '2-digit',
  })

  const banner =
    state === 'unreachable'
      ? { tone: 'warn-note', title: 'status.banner.unreachable.title', text: 'status.banner.unreachable.text' }
      : health === null
        ? null
        : health.status !== 'down' && violations > 0
          ? // The services answer but the records hold a step without an
            // approval: the page does not say that everything is fine.
            { tone: 'bad-note', title: 'status.banner.audit.title', text: 'status.banner.audit.text' }
          : health.status === 'ok'
          ? { tone: 'ok-note', title: 'status.banner.ok.title', text: 'status.banner.ok.text' }
          : health.status === 'degraded'
            ? { tone: 'warn-note', title: 'status.banner.degraded.title', text: 'status.banner.degraded.text' }
            : { tone: 'bad-note', title: 'status.banner.down.title', text: 'status.banner.down.text' }

  // The check at start-up is a developer's matter and stands in the panel at
  // the bottom, except when one fails: a failure is not to be folded away.
  const startupPart = health && (
    <Part
      title={t('status.startup.title')}
      summary={t('status.fold.startup.sum')}
      chips={
        <>
          {failed.length > 0
            ? sumChip('bad', t('status.fold.startup.fail', { count: number(failed.length) }))
            : sumChip('ok', t('status.fold.startup.pass', { count: number(passed) }))}
          {unknown > 0 && sumChip('neutral', t('status.fold.startup.unknown', { count: number(unknown) }))}
        </>
      }
      open={opened.includes('startup')}
      onToggle={() => toggle('startup')}
    >
      <ul className="fold-rows">{(opened.includes('startup') ? health.startup : failed).map(startupLine)}</ul>
      {opened.includes('startup') && (
        <p className="muted small fold-note">
          <Coded text={t('status.startup.note')} />
        </p>
      )}
    </Part>
  )

  return (
    <div className="stack-lg">
      <div className="stack">
        {/* The mode is said by its label alone; a sentence under the title
            repeated it (2026-12-04). A pause of the cloud calls is a label
            beside it. */}
        {health && (
          <div className="chips">
            <span className={health.mode.data === 'invalid' ? 'chip warn' : 'chip neutral'}>
              {t(`status.mode.${health.mode.data}` as TextKey)}
            </span>
            {health.mode.cloud_paused && <span className="chip warn">{t('status.mode.paused')}</span>}
          </div>
        )}
        <h1 className="h1">{t('status.title')}</h1>
        {/* The whole width: under the 72 characters of the other pages the
            sentence left its last word alone on a line (2026-12-04). */}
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
              <Coded text={t(banner.text as TextKey, { names: coreDown.map(name).join(', ') })} />
            </span>
            {health && (
              <span className="small checked-line">
                {t('status.banner.checked', {
                  time: time.format(new Date(health.checked_at)),
                  seconds: number(REFRESH_SECONDS),
                })}
              </span>
            )}
          </div>
          {/* A word and an arrow in the banner's own colour, as a finding
              of the record check leads to its request; a pill beside the
              state looked like a second card (2026-12-04). */}
          <button type="button" className="banner-go" onClick={refresh} disabled={checking}>
            {checking ? (
              t('status.checking')
            ) : (
              <>
                {t('status.check')} <span aria-hidden="true">→</span>
              </>
            )}
          </button>
        </section>
      )}

      <CloudReading api={api} />

      <TaggerSetup api={api} />

      {health && (
        <div className="stack">
          {failed.length > 0 && startupPart}
          <Part
            title={t('status.core')}
            summary={
              coreLook.length > 0
                ? t('status.fold.core.look', { count: number(core.length), look: number(coreLook.length) })
                : t('status.fold.core.sum', { count: number(core.length) })
            }
            chips={
              coreLook.length > 0
                ? sumChip('bad', t('status.fold.look', { count: number(coreLook.length) }))
                : sumChip('ok', t('status.fold.core.ok', { ok: number(core.length), count: number(core.length) }))
            }
            open={opened.includes('core')}
            onToggle={() => toggle('core')}
          >
            <ul className="fold-rows">{(opened.includes('core') ? core : coreLook).map(line)}</ul>
          </Part>
          <Part
            title={t('status.optional')}
            summary={
              optionalLook.length > 0
                ? t('status.fold.optional.look', { count: number(optional.length), look: number(optionalLook.length) })
                : t('status.fold.optional.sum', { count: number(optional.length) })
            }
            chips={
              optionalLook.length > 0
                ? sumChip('warn', t('status.fold.optional.down', { count: number(optionalLook.length) }))
                : sumChip('ok', t('status.fold.optional.ok', { ok: number(optional.length), count: number(optional.length) }))
            }
            open={opened.includes('optional')}
            onToggle={() => toggle('optional')}
          >
            <ul className="fold-rows">{(opened.includes('optional') ? optional : optionalLook).map(line)}</ul>
          </Part>
        </div>
      )}

      {/* What only a developer reads, closed at first (2026-12-08). */}
      <details className="developer">
        {/* Drawn like the parts above it: the same arrow, name and line. */}
        <summary className="card fold-head">
          <Chevron />
          <span className="fold-name">{t('status.developer.title')}</span>
          <span className="fold-sum">{t(measuring ? 'status.developer.running' : 'status.developer.text')}</span>
        </summary>
        <div className="stack">
          {failed.length === 0 && startupPart}
          <ReadingSignals api={api} />
          <ExtractionQuality api={api} onRunning={setMeasuring} />
        </div>
      </details>
    </div>
  )
}
