import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import {
  ApiError,
  type Api,
  type Interview,
  type RescheduleInput,
  type Schedule,
  type ScheduleInput,
  type SpecialDay,
} from '../api/client'
import { useApi } from '../api/context'
import { useSchedule } from '../api/useSchedule'
import { useAuth } from '../auth/context'
import { useRole } from '../role/context'
import { RoleNote } from '../components/RoleNote'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { OnlineChoice } from '../components/OnlineChoice'
import { PlaceLine } from '../components/PlaceLine'
import { Popover } from '../components/Popover'
import { HoursForm, ScheduleSummary } from '../components/ScheduleEditor'
import { SpecialDayForm, SpecialDayPeek } from '../components/SpecialDays'
import { SlotSuggestion } from '../components/SlotSuggestion'
import { ScheduleHint } from '../components/ScheduleHint'
import { TokenGate } from '../components/TokenGate'
import { WeekCalendar } from '../components/WeekCalendar'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { isAddress } from '../lib/place'
import { localInput, specialName, startOfWeek } from '../lib/week'
import { whoOf } from '../lib/who'
import type { TextKey } from '../locales'
import { DateTimeField } from '../components/DateField'
import { placeOf } from '../lib/zones'
import { Coded } from '../components/Coded'
import { InfoTip } from '../components/InfoTip'

const REASONS = [
  ['first interview', 'first_interview'],
  ['second interview', 'second_interview'],
  ['technical interview', 'technical_interview'],
  ['offer discussion', 'offer_discussion'],
] as const

type Notice = { kind: 'ok' | 'error'; text: string } | null

type Translate = ReturnType<typeof useI18n>['t']

// What the interview is for, as one phrase: the job title of the posting and
// the kind of interview ("Backend Developer pozisyonu için ilk görüşme"). None
// when the invitation named no posting (one made before postings were kept);
// the kind is then a chip of its own.
function roleOf(interview: Interview, t: Translate, lang: string): string | null {
  const reason = REASONS.find(([code]) => code === interview.reason)
  if (!interview.posting_title || !reason) return null
  const kind = t(`approvals.reason.${reason[1]}` as TextKey)
  // The kind starts the English phrase and is inside the Turkish one.
  return t('interviews.role', {
    title: interview.posting_title,
    reason: lang === 'tr' ? kind.toLocaleLowerCase('tr') : kind,
  })
}

// What the full card opens on: its summary, the new-time form or the
// cancel question.
type Panel = 'none' | 'time' | 'cancel'

function InterviewCard({
  api,
  interview,
  schedule,
  busy,
  onReschedule,
  onCancel,
  onOpenRoom,
  initialPanel = 'none',
}: {
  api: Api
  interview: Interview
  schedule: Schedule | null
  busy: boolean
  onReschedule: (input: RescheduleInput) => Promise<boolean>
  onCancel: () => Promise<boolean>
  onOpenRoom: () => Promise<void>
  // The step the box beside the calendar asked for: the card opens on it.
  initialPanel?: Panel
}) {
  const { t, lang, number } = useI18n()
  const recruits = useRole().role === 'recruiter'
  // Online meetings are on when our own meeting server is set (loading: yes).
  const online = schedule?.online_meetings !== false
  // One panel is open at a time: the new-time form or the cancel question.
  const [panel, setPanel] = useState<Panel>(initialPanel)
  // The card opens under a tall calendar, out of sight: it is brought into
  // view (jsdom has no scrolling, hence the check).
  const card = useRef<HTMLElement>(null)
  useEffect(() => {
    card.current?.scrollIntoView?.({ block: 'start', behavior: 'smooth' })
  }, [])
  // Counts the refusals of the form, so it asks for a free time by itself.
  const [refused, setRefused] = useState(0)
  const [form, setForm] = useState({
    start: localInput(interview.starts_at),
    minutes: interview.minutes,
    // An online address is not typed text: the form starts empty and the
    // move gets a new address (the old one is left out of the new e-mail).
    location: isAddress(interview.location) ? '' : interview.location,
    online: true,
  })

  const start = new Date(interview.starts_at)
  const end = new Date(start.getTime() + interview.minutes * 60_000)
  // The day only: the hours come right after it as a range, and a start time
  // here would show the start twice.
  const day = new Intl.DateTimeFormat(lang, { weekday: 'long', day: 'numeric', month: 'long' })
  const clock = new Intl.DateTimeFormat(lang, { hour: '2-digit', hourCycle: 'h23', minute: '2-digit' })
  const reason = REASONS.find(([code]) => code === interview.reason)
  const role = roleOf(interview, t, lang)
  const waiting = interview.open_change
  const chip = waiting ? 'chip warn' : 'chip ok'
  const stateKey: TextKey = waiting ? 'interviews.state.waiting' : 'interviews.state.scheduled'

  async function submit(event: FormEvent) {
    event.preventDefault()
    const done = await onReschedule({
      starts_at: new Date(form.start).toISOString(),
      minutes: form.minutes,
      location: form.location,
      online: form.online && online,
    })
    if (done) setPanel('none')
    else setRefused((n) => n + 1)
  }

  return (
    <article ref={card} className="card stack" aria-label={whoOf(interview)}>
      <div className="row">
        <span className={interview.name ? 'interview-name' : 'mono big'}>{whoOf(interview)}</span>
        {interview.name && (
          <span className="chip neutral mono" data-tip={t('interviews.code', { pseudonym: interview.pseudonym })}>
            {interview.pseudonym}
          </span>
        )}
        <span className="chip neutral">{t('interviews.number', { id: number(interview.id) })}</span>
        <span className={chip}>{t(stateKey)}</span>
        {reason && !role && <span className="chip neutral">{t(`approvals.reason.${reason[1]}` as TextKey)}</span>}
        <Link
          className="btn ghost compact push-right"
          to={`/candidate/${encodeURIComponent(interview.pseudonym)}`}
          aria-label={t('approvals.card.open', { pseudonym: interview.pseudonym })}
        >
          {t('approvals.card.link')}
        </Link>
      </div>
      {role && <p className="interview-role">{role}</p>}

      <div className="box">
        <span className="box-label">{t('interviews.time.title')}</span>
        <span className="box-text strong">
          {day.format(start)}
          {' · '}
          {t('approvals.time.value', { from: clock.format(start), to: clock.format(end) })}
        </span>
        <span className="box-text">{t('interviews.length', { minutes: number(interview.minutes) })}</span>
        <PlaceLine place={interview.location} ownServer={interview.own_server} note />
        {interview.own_server && (
          <div>
            <button type="button" className="btn primary compact" disabled={busy} onClick={() => void onOpenRoom()}>
              {busy ? t('interviews.room.opening') : t('interviews.room.open')}
            </button>
          </div>
        )}
        {interview.changes > 0 && (
          <span className="muted small">{t('interviews.changes', { count: number(interview.changes) })}</span>
        )}
      </div>

      {waiting && (
        <p className="notice" role="status">
          {t(waiting.action === 'cancel' ? 'interviews.waiting.cancel' : 'interviews.waiting.reschedule')}{' '}
          <Link className="btn ghost compact" to="/approvals">
            {t('interviews.waiting.open')}
          </Link>
        </p>
      )}

      {recruits && panel === 'time' && (
        <form className="stack rule-top" onSubmit={(event) => void submit(event)} aria-labelledby={`time-${interview.id}`}>
          <h2 id={`time-${interview.id}`} className="h2">
            {t('interviews.form.title', { pseudonym: whoOf(interview) })}
          </h2>
          <ScheduleHint schedule={schedule} />
          <SlotSuggestion
            api={api}
            start={form.start}
            minutes={form.minutes}
            interviewId={interview.id}
            retry={refused}
            onUse={(local) => setForm({ ...form, start: local })}
          />
          <div className="grid-form">
            <DateTimeField
              label={t('approvals.new.start')}
              value={form.start}
              required
              onChange={(start) => setForm({ ...form, start })}
            />
            <label className="field">
              <span className="field-label">{t('approvals.new.minutes')}</span>
              <input
                className="text-input"
                type="number"
                min={15}
                max={240}
                step={5}
                value={form.minutes}
                required
                onChange={(event) => setForm({ ...form, minutes: Number(event.target.value) })}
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
          </div>
          <OnlineChoice checked={form.online} onChange={(value) => setForm({ ...form, online: value })} available={online} />
          <div className="row">
            <button type="submit" className="btn primary" disabled={busy}>
              {busy ? t('approvals.new.busy') : t('interviews.form.submit')}
            </button>
            <button type="button" className="btn ghost" disabled={busy} onClick={() => setPanel('none')}>
              {t('interviews.form.back')}
            </button>
          </div>
        </form>
      )}

      {recruits && panel === 'cancel' && (
        <ConfirmDialog
          title={t('interviews.cancel.title')}
          text={t('interviews.cancel.question', { pseudonym: whoOf(interview) })}
          confirm={busy ? t('approvals.new.busy') : t('interviews.cancel.confirm')}
          cancel={t('interviews.cancel.back')}
          busy={busy}
          // The window closes either way: what went wrong is said on the page.
          onConfirm={() => void onCancel().then(() => setPanel('none'))}
          onClose={() => setPanel('none')}
        />
      )}

      {!waiting && !recruits && <RoleNote needs="recruiter" />}
      {!waiting && recruits && panel !== 'time' && (
        <div className="row">
          <button type="button" className="btn primary compact" onClick={() => setPanel('time')}>
            {t('interviews.reschedule')}
          </button>
          <button type="button" className="btn ghost compact" onClick={() => setPanel('cancel')}>
            {t('interviews.cancel')}
          </button>
        </div>
      )}
    </article>
  )
}

// Small line icons of the box beside the calendar, drawn in the text's colour.
const ICON = {
  width: 18,
  height: 18,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 2,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  'aria-hidden': true,
} as const
const PLACE_ICON = (
  <svg {...ICON}>
    <path d="M12 21s-7-6.2-7-11.5A7 7 0 0 1 19 9.5C19 14.8 12 21 12 21z" />
    <circle cx="12" cy="9.5" r="2.5" />
  </svg>
)
const ONLINE_ICON = (
  <svg {...ICON}>
    <rect x="3" y="6" width="13" height="12" rx="2" />
    <path d="M16 10l5-3v10l-5-3z" />
  </svg>
)
const CLOCK_ICON = (
  <svg {...ICON}>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v5l3 2" />
  </svg>
)
const MAIL_ICON = (
  <svg {...ICON}>
    <rect x="3" y="5" width="18" height="14" rx="2" />
    <path d="M3 7l9 6 9-6" />
  </svg>
)
const CLOSE_ICON = (
  <svg {...ICON}>
    <path d="M6 6l12 12M18 6L6 18" />
  </svg>
)

// The box that opens beside a meeting picked in the calendar: who, when,
// where, the invitation, and the actions. A new time and a cancellation are
// asked on the full card below the calendar (the form does not fit a box);
// the room opens from here.
function InterviewPeek({
  interview,
  busy,
  onOpenRoom,
  onFull,
  onClose,
}: {
  interview: Interview
  busy: boolean
  onOpenRoom: () => Promise<void>
  onFull: (panel: Panel) => void
  onClose: () => void
}) {
  const { t, lang, number } = useI18n()
  const recruits = useRole().role === 'recruiter'
  const start = new Date(interview.starts_at)
  const end = new Date(start.getTime() + interview.minutes * 60_000)
  const day = new Intl.DateTimeFormat(lang, { weekday: 'long', day: 'numeric', month: 'long' })
  const clock = new Intl.DateTimeFormat(lang, { hour: '2-digit', hourCycle: 'h23', minute: '2-digit' })
  const sentAt = new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'long', hour: '2-digit', hourCycle: 'h23', minute: '2-digit' })
  const reason = REASONS.find(([code]) => code === interview.reason)
  const role = roleOf(interview, t, lang)
  const waiting = interview.open_change
  const online = interview.own_server || isAddress(interview.location)
  // The language of the invitation; a code with no name is shown as it is.
  const known = interview.language === 'tr' || interview.language === 'en'
  const language = known ? t(`approvals.lang.${interview.language}` as TextKey) : interview.language

  return (
    <div className="peek">
      <button type="button" className="peek-close" aria-label={t('interviews.days.close')} onClick={onClose}>
        {CLOSE_ICON}
      </button>
      <div className="peek-head">
        <span className={waiting ? 'peek-mark waiting' : 'peek-mark'} aria-hidden="true" />
        <div className="stack-xs">
          <h2 className={interview.name ? 'peek-title' : 'peek-title mono'}>{whoOf(interview)}</h2>
          {role && <p className="peek-role">{role}</p>}
          <p className="peek-when">
            {day.format(start)}
            {' · '}
            {t('approvals.time.value', { from: clock.format(start), to: clock.format(end) })}
          </p>
          <Link
            className="peek-go"
            to={`/candidate/${encodeURIComponent(interview.pseudonym)}`}
            aria-label={t('approvals.card.open', { pseudonym: interview.pseudonym })}
          >
            {t('interviews.peek.card')} <span aria-hidden="true">→</span>
          </Link>
        </div>
      </div>
      <div className="row peek-chips">
        {interview.name && (
          <span className="chip neutral mono" data-tip={t('interviews.code', { pseudonym: interview.pseudonym })}>
            {interview.pseudonym}
          </span>
        )}
        <span className="chip neutral">{t('interviews.number', { id: number(interview.id) })}</span>
        <span className={waiting ? 'chip warn' : 'chip ok'}>
          {t(waiting ? 'interviews.state.waiting' : 'interviews.state.scheduled')}
        </span>
        {reason && !role && <span className="chip neutral">{t(`approvals.reason.${reason[1]}` as TextKey)}</span>}
      </div>
      <div className="peek-rows">
        {interview.location !== '' && (
          <div className="peek-row">
            {online ? ONLINE_ICON : PLACE_ICON}
            <div className="peek-cell">
              <PlaceLine place={interview.location} ownServer={interview.own_server} note />
            </div>
          </div>
        )}
        <div className="peek-row">
          {CLOCK_ICON}
          <span>
            {t('interviews.length', { minutes: number(interview.minutes) })} · {language}
          </span>
        </div>
        <div className="peek-row">
          {MAIL_ICON}
          <div className="peek-cell">
            <span>{t('interviews.peek.sent')}</span>
            <span className="muted small">{sentAt.format(new Date(interview.sent_at))}</span>
            {interview.changes > 0 && (
              <span className="muted small">{t('interviews.changes', { count: number(interview.changes) })}</span>
            )}
          </div>
        </div>
      </div>
      {waiting && (
        <p className="notice peek-note" role="status">
          {t(waiting.action === 'cancel' ? 'interviews.waiting.cancel' : 'interviews.waiting.reschedule')}{' '}
          <Link className="peek-go" to="/approvals">
            {t('interviews.waiting.open')} <span aria-hidden="true">→</span>
          </Link>
        </p>
      )}
      {(interview.own_server || (!waiting && recruits)) && (
        <div className="peek-acts">
          {interview.own_server && (
            <button type="button" className="btn primary wide" disabled={busy} onClick={() => void onOpenRoom()}>
              {busy ? t('interviews.room.opening') : t('interviews.room.open')}
            </button>
          )}
          {!waiting && recruits && (
            <>
              <button type="button" className="btn ghost" onClick={() => onFull('time')}>
                {t('interviews.reschedule')}
              </button>
              <button type="button" className="btn ghost peek-cancel" onClick={() => onFull('cancel')}>
                {t('interviews.cancel')}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  )
}

export function Interviews({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const { t, lang } = useI18n()
  const { hasToken, forget } = useAuth()
  // Names are shown to the role of the tab, and a change is asked in it.
  const asker = useRole().role ?? undefined
  const [interviews, setInterviews] = useState<Interview[] | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [notice, setNotice] = useState<Notice>(null)
  const [gateMessage, setGateMessage] = useState<TextKey | null>(null)
  // The week on show (null until the list is here) and the meeting picked.
  const [schedule, setSchedule] = useSchedule(api)
  const [savingHours, setSavingHours] = useState(false)
  // Which setting of the calendar card is open: one form at a time.
  const [setting, setSetting] = useState<'hours' | 'days' | null>(null)
  const [week, setWeek] = useState<Date | null>(null)
  // The meeting picked in the calendar and what it is drawn as: the box
  // opens beside it.
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [anchor, setAnchor] = useState<HTMLElement | null>(null)
  // The meeting whose full card is open below the calendar, and on what.
  const [full, setFull] = useState<{ id: number; panel: Panel } | null>(null)
  // The date (YYYY-MM-DD) of the special day picked on the calendar.
  const [pickedDay, setPickedDay] = useState<string | null>(null)
  const [dayAnchor, setDayAnchor] = useState<HTMLElement | null>(null)
  // The candidates' names, by interview number, and the person they were
  // asked for: a showing is written down with the role, so a switch of
  // role asks again (and is written down again).
  const [names, setNames] = useState<{ asker: string; byId: Map<number, string> } | null>(null)
  const closePeek = useCallback(() => setSelectedId(null), [])
  const closeDay = useCallback(() => setPickedDay(null), [])

  // What a refusal looks like on this screen: a wrong or missing key sends
  // the person back to the key field, anything else is said in a notice.
  const failed = useCallback(
    (error: unknown) => {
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
      setNotice({ kind: 'error', text: t('common.error.server', { detail: shownDetail(detail, t) }) })
    },
    [forget, t],
  )

  useEffect(() => {
    if (!hasToken) return
    let current = true
    api
      .listInterviews()
      .then((list) => {
        if (!current) return
        setInterviews(list)
        setGateMessage(null)
        // Open on the week of the next meeting still to come, or of the last
        // one when none is left, or on this week when there is none at all.
        const now = Date.now()
        const kept = list.filter((i) => i.state !== 'cancelled')
        const upcoming = kept.filter((i) => Date.parse(i.starts_at) >= now).sort((a, b) => (a.starts_at < b.starts_at ? -1 : 1))
        const past = kept.sort((a, b) => (a.starts_at < b.starts_at ? 1 : -1))
        const target = upcoming[0] ?? past[0]
        setWeek(startOfWeek(target ? new Date(target.starts_at) : new Date()))
      })
      .catch((error: unknown) => {
        if (!current) return
        setInterviews([])
        // The calendar is shown all the same, on this week.
        setWeek(startOfWeek(new Date()))
        failed(error)
      })
    return () => {
      current = false
    }
  }, [api, hasToken, failed])

  // The names are asked for again when the list changes (a move or a
  // cancel) or another person is picked. A refusal leaves the codes on
  // the screen: the page works the same without names.
  useEffect(() => {
    if (!hasToken || !asker || interviews === null) return
    let current = true
    api
      .listInterviewNames(asker)
      .then((list) => {
        if (current) setNames({ asker, byId: new Map(list.map((n) => [n.interview_id, n.name])) })
      })
      .catch(() => undefined)
    return () => {
      current = false
    }
  }, [api, hasToken, asker, interviews])

  // Opens the room of an interview as its host, in a new tab. The tab is
  // opened first, in the click itself: a browser lets a click open a tab but
  // not a callback that comes after a wait. The link holds a token, so it is
  // used once and not kept anywhere.
  async function openRoom(interview: Interview) {
    setBusyId(interview.id)
    setNotice(null)
    const tab = window.open('about:blank', '_blank')
    if (tab) tab.opener = null
    try {
      const link = await api.hostLink(interview.id)
      const opens = new Date(link.opens_at)
      if (Date.now() < opens.getTime()) {
        tab?.close()
        const when = new Intl.DateTimeFormat(lang, {
          weekday: 'long',
          day: 'numeric',
          month: 'long',
          hour: '2-digit',
          hourCycle: 'h23',
          minute: '2-digit',
        }).format(opens)
        setNotice({ kind: 'error', text: t('interviews.room.early', { time: when }) })
        return
      }
      if (tab) tab.location.href = link.url
      else setNotice({ kind: 'error', text: t('interviews.room.blocked') })
    } catch (error) {
      tab?.close()
      failed(error)
    } finally {
      setBusyId(null)
    }
  }

  async function change(
    interview: Interview,
    make: () => Promise<unknown>,
    done: 'interviews.done.reschedule' | 'interviews.done.cancel',
  ): Promise<boolean> {
    setBusyId(interview.id)
    setNotice(null)
    try {
      await make()
      setInterviews(await api.listInterviews())
      setNotice({ kind: 'ok', text: t(done, { pseudonym: whoOf(interview) }) })
      return true
    } catch (error) {
      failed(error)
      return false
    } finally {
      setBusyId(null)
    }
  }

  async function saveHours(input: ScheduleInput): Promise<boolean> {
    setSavingHours(true)
    setNotice(null)
    try {
      setSchedule(await api.saveSchedule(input))
      setNotice({ kind: 'ok', text: t('interviews.hours.done') })
      return true
    } catch (error) {
      failed(error)
      return false
    } finally {
      setSavingHours(false)
    }
  }

  // Keeps or removes a special day; the answer is the whole schedule.
  async function changeDays(make: () => Promise<Schedule>, done: 'interviews.days.done' | 'interviews.days.removed') {
    setSavingHours(true)
    setNotice(null)
    try {
      setSchedule(await make())
      setNotice({ kind: 'ok', text: t(done) })
      return true
    } catch (error) {
      failed(error)
      return false
    } finally {
      setSavingHours(false)
    }
  }

  // A cancelled interview leaves the calendar: it will not take place, and
  // its steps stay in the approval queue.
  const byId = names !== null && names.asker === asker ? names.byId : null
  const live =
    interviews?.filter((i) => i.state !== 'cancelled').map((i) => ({ ...i, name: byId?.get(i.id) })) ?? null
  const selected = live?.find((i) => i.id === selectedId) ?? null
  const opened = live?.find((i) => i.id === full?.id) ?? null
  const pickedSpecial = schedule?.special_days.find((d) => d.day === pickedDay) ?? null

  return (
    <div className="stack-lg">
      <div className="stack">
        <h1 className="h1">{t('interviews.title')}</h1>
        <p className="lead">
          {t('interviews.intro')}{' '}
          <InfoTip label={t('interviews.title')}>{t('interviews.intro.more')}</InfoTip>
        </p>
      </div>

      {!hasToken ? (
        <TokenGate message={gateMessage} />
      ) : (
        <div className="stack-lg">
          {notice && (
            <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'} role="status">
              <Coded text={notice.text} />
            </p>
          )}
          {/* One card: the calendar, the working schedule it is drawn on in
              one line above it, and the two settings, opened from the
              header one at a time. The interviews come first: the settings
              change seldom. */}
          <section className="card stack" aria-labelledby="cal-title">
            <div className="row">
              <h2 id="cal-title" className="h2">
                {t('interviews.cal.title')}
              </h2>
              {schedule && (
                <>
                  <span className="muted small">
                    {schedule.timezone
                      ? t('interviews.hours.zone', { zone: placeOf(schedule.timezone, t), offset: schedule.offset })
                      : t('interviews.hours.zoneMachine', { offset: schedule.offset })}
                  </span>
                  <button
                    type="button"
                    className="btn ghost compact push-right"
                    aria-expanded={setting === 'hours'}
                    onClick={() => setSetting(setting === 'hours' ? null : 'hours')}
                  >
                    {t('interviews.hours.open')}
                  </button>
                  <button
                    type="button"
                    className="btn ghost compact"
                    aria-expanded={setting === 'days'}
                    onClick={() => setSetting(setting === 'days' ? null : 'days')}
                  >
                    {t('interviews.days.open')}
                  </button>
                </>
              )}
            </div>
            {schedule && <ScheduleSummary schedule={schedule} />}
            {schedule && setting === 'hours' && (
              <HoursForm schedule={schedule} busy={savingHours} onSave={saveHours} onClose={() => setSetting(null)} />
            )}
            {schedule && setting === 'days' && (
              <SpecialDayForm
                busy={savingHours}
                onPut={(day: SpecialDay) => changeDays(() => api.putSpecialDay(day), 'interviews.days.done')}
                onClose={() => setSetting(null)}
              />
            )}
            {live === null || interviews === null || week === null ? (
              <p className="muted">{t('interviews.loading')}</p>
            ) : (
              <div className="stack rule-top">
                {/* The calendar is always there, empty too: the working
                    hours, the lunch break and the days off are on it. Above
                    it, why it holds no interview: none was sent, or every
                    one sent was cancelled ("none sent yet" would then be
                    wrong). */}
                {live.length === 0 && (
                  <p className="muted">
                    {t(interviews.length > 0 ? 'interviews.allCancelled' : 'interviews.empty')}
                  </p>
                )}
                <WeekCalendar
                  interviews={live}
                  week={week}
                  selectedId={selectedId}
                  onSelect={(id, element) => {
                    setPickedDay(null)
                    setAnchor(element)
                    setSelectedId(id === selectedId ? null : id)
                  }}
                  onWeek={(monday) => {
                    setSelectedId(null)
                    setPickedDay(null)
                    setWeek(monday)
                  }}
                  onDay={(day, element) => {
                    setSelectedId(null)
                    setDayAnchor(element)
                    setPickedDay(day.day === pickedDay ? null : day.day)
                  }}
                  schedule={schedule}
                />
              </div>
            )}
          </section>
          {live !== null && interviews !== null && week !== null && (
            <>
              {pickedSpecial && (
                <Popover anchor={dayAnchor} label={specialName(pickedSpecial, lang)} onClose={closeDay}>
                  <SpecialDayPeek
                    day={pickedSpecial}
                    busy={savingHours}
                    onDelete={(day) => changeDays(() => api.deleteSpecialDay(day), 'interviews.days.removed')}
                    onClose={closeDay}
                  />
                </Popover>
              )}
              {selected && (
                <Popover anchor={anchor} label={whoOf(selected)} onClose={closePeek}>
                  <InterviewPeek
                    interview={selected}
                    busy={busyId === selected.id}
                    onOpenRoom={() => openRoom(selected)}
                    onFull={(panel) => {
                      setSelectedId(null)
                      setFull({ id: selected.id, panel })
                    }}
                    onClose={closePeek}
                  />
                </Popover>
              )}
              {opened && (
                <InterviewCard
                  api={api}
                  key={`${opened.id}-${full?.panel}`}
                  interview={opened}
                  schedule={schedule}
                  busy={busyId === opened.id}
                  initialPanel={full?.panel}
                  onReschedule={(input) =>
                    change(
                      opened,
                      () => api.requestReschedule(opened.id, { ...input, requested_by: asker }),
                      'interviews.done.reschedule',
                    )
                  }
                  onCancel={() =>
                    change(opened, () => api.requestCancel(opened.id, asker), 'interviews.done.cancel')
                  }
                  onOpenRoom={() => openRoom(opened)}
                />
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
