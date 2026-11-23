import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router'
import {
  ApiError,
  type Api,
  type Approval,
  type AuditSummary,
  type CvSummary,
  type Preview,
} from '../api/client'
import { OnlineChoice } from '../components/OnlineChoice'
import { PlaceLine } from '../components/PlaceLine'
import { SlotSuggestion } from '../components/SlotSuggestion'
import { ScheduleHint } from '../components/ScheduleHint'
import { TokenGate } from '../components/TokenGate'
import { useAuth } from '../auth/context'
import { useApi } from '../api/context'
import { useSchedule } from '../api/useSchedule'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { shownDetail } from '../lib/detail'
import { localInput } from '../lib/week'

const REASONS = [
  ['first interview', 'first_interview'],
  ['second interview', 'second_interview'],
  ['technical interview', 'technical_interview'],
  ['offer discussion', 'offer_discussion'],
] as const

const APPROVER_KEY = 'citehire.approver'

type State = 'pending' | 'approved' | 'sent' | 'rejected'

function stateOf(approval: Approval): State {
  if (approval.sent) return 'sent'
  return approval.status
}

// The line of the log for an event: a change to a sent invitation (a
// reschedule or a cancel) names its kind; the decisions read the same.
function auditKey(action: string, kind: 'requested' | 'approved' | 'rejected' | 'sent'): TextKey {
  if (action !== 'invitation') {
    if (kind === 'requested') return 'approvals.audit.requestedChange'
    if (kind === 'sent') return 'approvals.audit.sentChange'
  }
  return `approvals.audit.${kind}` as TextKey
}

function storedApprover(): string {
  try {
    return window.sessionStorage.getItem(APPROVER_KEY) ?? ''
  } catch {
    return ''
  }
}

// The wanted start of a new proposal until the server has suggested one:
// at ten in the morning, and not before the given number of days (of 24
// hours) from now, in local time, as a datetime-local field wants it.
function inDaysAtTen(days: number): string {
  const now = new Date()
  const day = new Date(now)
  day.setDate(day.getDate() + days)
  day.setHours(10, 0, 0, 0)
  // After ten in the morning, ten o'clock of that day is less than the
  // notice: take the next day.
  if (day.getTime() < now.getTime() + days * 86_400_000) day.setDate(day.getDate() + 1)
  return localInput(day.toISOString())
}

// What the server asks for when nothing says otherwise (config.MIN_NOTICE_DAYS).
const DEFAULT_NOTICE_DAYS = 3

function RequestCard({
  api,
  approval,
  approver,
  busy,
  onApprove,
  onReject,
  onSend,
}: {
  api: Api
  approval: Approval
  approver: string
  busy: boolean
  onApprove: () => void
  onReject: () => void
  onSend: () => void
}) {
  const { t, lang, number } = useI18n()
  const [preview, setPreview] = useState<Preview | null | 'failed'>(null)
  const state = stateOf(approval)

  useEffect(() => {
    let current = true
    api
      .readPreview(approval.id)
      .then((shown) => current && setPreview(shown))
      .catch(() => current && setPreview('failed'))
    return () => {
      current = false
    }
  }, [api, approval.id])

  const start = new Date(approval.starts_at)
  const end = new Date(start.getTime() + approval.minutes * 60_000)
  // The day only: the hours come right after it as a range, and a start time
  // here would show the start twice.
  const day = new Intl.DateTimeFormat(lang, { weekday: 'long', day: 'numeric', month: 'long' })
  const clock = new Intl.DateTimeFormat(lang, { hour: '2-digit', minute: '2-digit' })
  const reason = REASONS.find(([code]) => code === approval.reason)
  const chip = {
    pending: 'chip warn',
    approved: 'chip warn',
    sent: 'chip ok',
    rejected: 'chip bad',
  }[state]

  return (
    <article className="card stack" aria-label={approval.pseudonym}>
      <div className="row">
        <span className="mono big">{approval.pseudonym}</span>
        <span className={chip}>{t(`approvals.state.${state}` as TextKey)}</span>
        {reason && <span className="chip neutral">{t(`approvals.reason.${reason[1]}` as TextKey)}</span>}
        {approval.action === 'reschedule' && <span className="chip neutral">{t('approvals.kind.reschedule')}</span>}
        {approval.action === 'cancel' && <span className="chip neutral">{t('approvals.kind.cancel')}</span>}
      </div>

      <div className="pair">
        <div className="box locked-box">
          <span className="box-label">{t('approvals.identity.title')}</span>
          <span className="box-text">
            {t(
              state === 'sent'
                ? 'approvals.identity.sent'
                : state === 'rejected'
                  ? 'approvals.identity.rejected'
                  : 'approvals.identity.pending',
            )}
          </span>
        </div>
        <div className="box">
          <span className="box-label">
            {t(
              approval.action === 'cancel'
                ? 'approvals.time.titleCancel'
                : approval.action === 'reschedule'
                  ? 'approvals.time.titleChange'
                  : 'approvals.time.title',
            )}
          </span>
          <span className="box-text strong">
            {day.format(start)}
            {' · '}
            {t('approvals.time.value', { from: clock.format(start), to: clock.format(end) })}
          </span>
          {/* A cancel carries no place: the meeting is not taking place. */}
          {approval.action !== 'cancel' && <PlaceLine place={approval.location} ownServer={approval.own_server} />}
          <span className="muted small">{t('approvals.new.minutes')}: {number(approval.minutes)}</span>
        </div>
      </div>

      <div className="box">
        <span className="box-label">
          {t(approval.action === 'invitation' ? 'approvals.preview.title' : 'approvals.preview.titleChange')}
        </span>
        {preview === null ? (
          <span className="muted small">{t('approvals.preview.loading')}</span>
        ) : preview === 'failed' ? (
          <span className="muted small">{t('approvals.preview.failed')}</span>
        ) : (
          <>
            <strong className="box-text">
              {t('approvals.preview.subject', { subject: preview.subject })}
            </strong>
            <p className="letter" lang={approval.language}>
              {preview.body}
            </p>
            <span className="chip neutral self-start">{preview.attachment}</span>
          </>
        )}
      </div>

      <div className="row">
        {state === 'pending' && (
          <>
            <button type="button" className="btn primary" disabled={busy} onClick={onApprove}>
              {busy ? t('approvals.approve.busy') : t('approvals.approve')}
            </button>
            <button type="button" className="btn danger" disabled={busy} onClick={onReject}>
              {t('approvals.reject')}
            </button>
          </>
        )}
        {state === 'approved' && (
          <button type="button" className="btn primary" disabled={busy} onClick={onSend}>
            {busy ? t('approvals.approve.busy') : t('approvals.resend')}
          </button>
        )}
        <Link
          className="btn ghost"
          to={`/candidate/${encodeURIComponent(approval.pseudonym)}`}
          aria-label={t('approvals.card.open', { pseudonym: approval.pseudonym })}
        >
          {t('approvals.card.link')}
        </Link>
      </div>
      {state === 'pending' && approver.trim() === '' && (
        <span className="muted small">{t('approvals.noName')}</span>
      )}
    </article>
  )
}

export function Approvals({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const [schedule] = useSchedule(api)
  // Online meetings are on when our own meeting server is set (loading: yes).
  const online = schedule?.online_meetings !== false
  const { t, lang, number } = useI18n()
  const { hasToken, forget } = useAuth()
  const [params] = useSearchParams()
  const [approvals, setApprovals] = useState<Approval[] | null>(null)
  const [audit, setAudit] = useState<AuditSummary | null>(null)
  const [pool, setPool] = useState<CvSummary[]>([])
  const [approver, setApprover] = useState(storedApprover)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [notice, setNotice] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const [gateMessage, setGateMessage] = useState<TextKey | null>(null)
  // Counts the refusals of the form, so it asks for a free time by itself.
  const [refused, setRefused] = useState(0)
  const [formOpen, setFormOpen] = useState(params.has('candidate'))
  const [form, setForm] = useState({
    pseudonym: params.get('candidate') ?? '',
    reason: 'first interview',
    start: inDaysAtTen(DEFAULT_NOTICE_DAYS),
    minutes: 45,
    location: '',
    online: true,
    language: lang as string,
  })
  // The start the server suggested by itself when the form opened (null
  // when none was asked or the person has typed another one since).
  const [auto, setAuto] = useState<string | null>(null)
  const autoAsked = useRef(false)
  const noticeDays = schedule?.min_notice_days ?? DEFAULT_NOTICE_DAYS

  // A new proposal gets a suggested time by itself: at least the notice
  // ahead, inside the working hours, clear of the lunch break, the holidays
  // and the other interviews. A person who has typed a start is not
  // overwritten, and a refusal or no answer leaves the wanted default.
  useEffect(() => {
    if (!formOpen) {
      autoAsked.current = false
      return
    }
    if (autoAsked.current || schedule === null || !hasToken) return
    autoAsked.current = true
    let current = true
    api
      .suggestSlot({
        starts_at: new Date(inDaysAtTen(noticeDays)).toISOString(),
        minutes: 45,
        min_days: noticeDays,
      })
      .then((answer) => {
        if (!current || !answer.starts_at) return
        const local = localInput(answer.starts_at)
        setForm((was) => (was.start === inDaysAtTen(DEFAULT_NOTICE_DAYS) || was.start === inDaysAtTen(noticeDays) ? { ...was, start: local } : was))
        setAuto(local)
      })
      .catch(() => {})
    return () => {
      current = false
    }
  }, [formOpen, schedule, hasToken, api, noticeDays])
  const [adding, setAdding] = useState(false)

  const failed = useCallback(
    (error: unknown, key: 'approvals.failed.action' | 'approvals.failed.send' = 'approvals.failed.action') => {
      if (error instanceof ApiError && error.status === 401) {
        forget()
        setGateMessage('approvals.token.rejected')
        return
      }
      if (error instanceof ApiError && error.status === 503) {
        forget()
        setGateMessage('approvals.token.off')
        return
      }
      if (error instanceof ApiError && error.unreachable) {
        setNotice({ kind: 'error', text: t('common.error.network') })
        return
      }
      const detail = error instanceof Error ? error.message : String(error)
      setNotice({ kind: 'error', text: t(key, { detail: shownDetail(detail, t) }) })
    },
    [forget, t],
  )

  const reload = useCallback(async () => {
    const [list, summary] = await Promise.all([api.listApprovals(), api.readAudit()])
    setApprovals(list)
    setAudit(summary)
  }, [api])

  useEffect(() => {
    if (!hasToken) return
    let current = true
    Promise.all([api.listApprovals(), api.readAudit(), api.listCvs()])
      .then(([list, summary, cvs]) => {
        if (!current) return
        setApprovals(list)
        setAudit(summary)
        setPool(cvs)
        setGateMessage(null)
      })
      .catch((error: unknown) => {
        if (!current) return
        setApprovals([])
        failed(error)
      })
    return () => {
      current = false
    }
  }, [api, hasToken, failed])

  function rememberApprover(value: string) {
    setApprover(value)
    try {
      window.sessionStorage.setItem(APPROVER_KEY, value)
    } catch {
      // Storage closed: the name holds until the page is reloaded.
    }
  }

  async function approve(approval: Approval) {
    const who = approver.trim()
    if (who === '') {
      setNotice({ kind: 'error', text: t('approvals.noName') })
      return
    }
    setBusyId(approval.id)
    setNotice(null)
    try {
      await api.decide(approval.id, true, who, '')
    } catch (error) {
      failed(error)
      setBusyId(null)
      return
    }
    await send(approval)
  }

  async function send(approval: Approval) {
    setBusyId(approval.id)
    setNotice(null)
    try {
      await api.sendInvitation(approval.id)
    } catch (error) {
      failed(error, 'approvals.failed.send')
    } finally {
      setBusyId(null)
    }
    try {
      await reload()
    } catch (error) {
      failed(error)
    }
  }

  async function reject(approval: Approval) {
    const who = approver.trim()
    if (who === '') {
      setNotice({ kind: 'error', text: t('approvals.noName') })
      return
    }
    setBusyId(approval.id)
    setNotice(null)
    try {
      await api.decide(approval.id, false, who, '')
      await reload()
    } catch (error) {
      failed(error)
    } finally {
      setBusyId(null)
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault()
    if (form.pseudonym === '') return
    setAdding(true)
    setNotice(null)
    try {
      await api.requestApproval({
        pseudonym: form.pseudonym,
        reason: form.reason,
        starts_at: new Date(form.start).toISOString(),
        minutes: Number(form.minutes),
        location: form.location.trim(),
        online: form.online && online,
        language: form.language,
      })
      await reload()
      setFormOpen(false)
      setNotice({ kind: 'ok', text: t('approvals.new.done', { pseudonym: form.pseudonym }) })
    } catch (error) {
      failed(error)
      setRefused((n) => n + 1)
    } finally {
      setAdding(false)
    }
  }

  const events = (approvals ?? [])
    .flatMap((a) => [
      { at: a.requested_at, kind: 'requested' as const, a },
      ...(a.decided_at
        ? [{ at: a.decided_at, kind: (a.status === 'rejected' ? 'rejected' : 'approved') as 'approved' | 'rejected', a }]
        : []),
      ...(a.completed_at ? [{ at: a.completed_at, kind: 'sent' as const, a }] : []),
    ])
    .sort((x, y) => (x.at < y.at ? 1 : -1))
    .slice(0, 12)
  const sentCount = (approvals ?? []).filter((a) => a.sent && a.action === 'invitation').length
  const clock = new Intl.DateTimeFormat(lang, { hour: '2-digit', minute: '2-digit' })
  const queue = [...(approvals ?? [])].sort((a, b) => {
    const rank = { pending: 0, approved: 1, sent: 2, rejected: 3 } as const
    return rank[stateOf(a)] - rank[stateOf(b)] || b.id - a.id
  })

  return (
    <div className="stack-lg">
      <div className="stack">
        <h1 className="h1">{t('approvals.title')}</h1>
        <p className="lead">{t('approvals.intro')}</p>
      </div>

      {!hasToken ? (
        <TokenGate message={gateMessage} />
      ) : (
        <div className="split">
          <div className="grow stack-lg">
            <section className="card stack">
              <div className="row between">
                <label className="field grow-field">
                  <span className="field-label">{t('approvals.who.label')}</span>
                  <input
                    className="text-input"
                    type="text"
                    value={approver}
                    placeholder={t('approvals.who.placeholder')}
                    maxLength={100}
                    onChange={(event) => rememberApprover(event.target.value)}
                  />
                </label>
                <div className="row">
                  <button type="button" className="btn ghost compact" onClick={() => setFormOpen((open) => !open)}>
                    {t('approvals.new.open')}
                  </button>
                  <button type="button" className="btn ghost compact" onClick={forget}>
                    {t('approvals.token.forget')}
                  </button>
                </div>
              </div>
              <span className="muted small">{t('approvals.who.hint')}</span>
            </section>

            {formOpen && (
              <form className="card stack" onSubmit={(event) => void add(event)} aria-labelledby="new-title">
                <h2 id="new-title" className="h2">
                  {t('approvals.new.title')}
                </h2>
                <ScheduleHint schedule={schedule} />
                <SlotSuggestion
                  api={api}
                  start={form.start}
                  minutes={Number(form.minutes)}
                  minDays={noticeDays}
                  retry={refused}
                  onUse={(local) => setForm({ ...form, start: local })}
                />
                {auto !== null && form.start === auto && (
                  <p className="muted small">{t('approvals.new.auto', { days: number(noticeDays) })}</p>
                )}
                {pool.length === 0 ? (
                  <p className="muted small">{t('approvals.new.noPool')}</p>
                ) : (
                  <div className="grid-form">
                    <label className="field">
                      <span className="field-label">{t('approvals.new.candidate')}</span>
                      <select
                        value={form.pseudonym}
                        onChange={(event) => setForm({ ...form, pseudonym: event.target.value })}
                        required
                      >
                        <option value="" />
                        {pool.map((cv) => (
                          <option key={cv.pseudonym} value={cv.pseudonym}>
                            {cv.pseudonym}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="field">
                      <span className="field-label">{t('approvals.new.reason')}</span>
                      <select
                        value={form.reason}
                        onChange={(event) => setForm({ ...form, reason: event.target.value })}
                      >
                        {REASONS.map(([code, key]) => (
                          <option key={code} value={code}>
                            {t(`approvals.reason.${key}` as TextKey)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="field">
                      <span className="field-label">{t('approvals.new.start')}</span>
                      <input
                        className="text-input"
                        type="datetime-local"
                        value={form.start}
                        onChange={(event) => setForm({ ...form, start: event.target.value })}
                        required
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">{t('approvals.new.minutes')}</span>
                      <input
                        className="text-input"
                        type="number"
                        min={15}
                        max={240}
                        value={form.minutes}
                        onChange={(event) => setForm({ ...form, minutes: Number(event.target.value) })}
                        required
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">{t('approvals.new.location')}</span>
                      <input
                        className="text-input"
                        type="text"
                        maxLength={120}
                        value={form.location}
                        onChange={(event) => setForm({ ...form, location: event.target.value })}
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">{t('approvals.new.language')}</span>
                      <select
                        value={form.language}
                        onChange={(event) => setForm({ ...form, language: event.target.value })}
                      >
                        <option value="tr">{t('approvals.lang.tr')}</option>
                        <option value="en">{t('approvals.lang.en')}</option>
                      </select>
                    </label>
                  </div>
                )}
                {pool.length > 0 && (
                  <OnlineChoice checked={form.online} onChange={(value) => setForm({ ...form, online: value })} available={online} />
                )}
                <div>
                  <button type="submit" className="btn primary" disabled={adding || pool.length === 0}>
                    {adding ? t('approvals.new.busy') : t('approvals.new.submit')}
                  </button>
                </div>
              </form>
            )}

            <div role="status" aria-live="polite">
              {notice && <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'}>{notice.text}</p>}
            </div>

            {approvals === null ? (
              <p className="muted" role="status">
                {t('approvals.loading')}
              </p>
            ) : queue.length === 0 ? (
              <p className="card muted">{t('approvals.empty')}</p>
            ) : (
              queue.map((approval) => (
                <RequestCard
                  key={approval.id}
                  api={api}
                  approval={approval}
                  approver={approver}
                  busy={busyId === approval.id}
                  onApprove={() => void approve(approval)}
                  onReject={() => void reject(approval)}
                  onSend={() => void send(approval)}
                />
              ))
            )}
          </div>

          <aside className="card stack side" aria-label={t('approvals.audit.title')}>
            <h2 className="h2">{t('approvals.audit.title')}</h2>
            {events.length === 0 ? (
              <p className="muted small">{t('approvals.audit.none')}</p>
            ) : (
              <ol
                className="steps scroll-y scroll-audit"
                tabIndex={0}
                aria-label={t('approvals.audit.title')}
              >
                {events.map((event) => (
                  <li key={`${event.a.id}-${event.kind}`}>
                    <span className="mono muted">{clock.format(new Date(event.at))}</span>
                    {' · '}
                    {t(auditKey(event.a.action, event.kind), {
                      pseudonym: event.a.pseudonym,
                      who: event.a.decided_by ?? '',
                      kind: t(
                        event.a.action === 'cancel' ? 'approvals.audit.kind.cancel' : 'approvals.audit.kind.reschedule',
                      ),
                    })}
                  </li>
                ))}
              </ol>
            )}
            <div className="stack tight rule-top">
              <strong>{t('approvals.audit.sentCount', { count: sentCount })}</strong>
              {audit && (
                <span className={audit.violations === 0 ? 'small' : 'notice bad small'}>
                  {audit.violations === 0
                    ? t('approvals.audit.check.ok', {
                        requests: audit.requests,
                        openings: audit.openings,
                      })
                    : t('approvals.audit.check.bad', {
                        violations: audit.violations,
                        unapproved: audit.unapproved,
                      })}
                </span>
              )}
              <span className="muted small">{t('approvals.audit.note')}</span>
            </div>
          </aside>
        </div>
      )}
    </div>
  )
}
