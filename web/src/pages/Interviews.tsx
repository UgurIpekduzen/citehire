import { useCallback, useEffect, useState, type FormEvent } from 'react'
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
import { useTeam } from '../team/context'
import { OnlineChoice } from '../components/OnlineChoice'
import { PlaceLine } from '../components/PlaceLine'
import { ScheduleEditor } from '../components/ScheduleEditor'
import { SpecialDayCard, SpecialDays } from '../components/SpecialDays'
import { SlotSuggestion } from '../components/SlotSuggestion'
import { ScheduleHint } from '../components/ScheduleHint'
import { TokenGate } from '../components/TokenGate'
import { WeekCalendar } from '../components/WeekCalendar'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { isAddress } from '../lib/place'
import { localInput, startOfWeek } from '../lib/week'
import type { TextKey } from '../locales'
import { Coded } from '../components/Coded'

const REASONS = [
  ['first interview', 'first_interview'],
  ['second interview', 'second_interview'],
  ['technical interview', 'technical_interview'],
  ['offer discussion', 'offer_discussion'],
] as const

type Notice = { kind: 'ok' | 'error'; text: string } | null

function InterviewCard({
  api,
  interview,
  schedule,
  busy,
  onReschedule,
  onCancel,
  onOpenRoom,
}: {
  api: Api
  interview: Interview
  schedule: Schedule | null
  busy: boolean
  onReschedule: (input: RescheduleInput) => Promise<boolean>
  onCancel: () => Promise<boolean>
  onOpenRoom: () => Promise<void>
}) {
  const { t, lang, number } = useI18n()
  // Online meetings are on when our own meeting server is set (loading: yes).
  const online = schedule?.online_meetings !== false
  // One panel is open at a time: the new-time form or the cancel question.
  const [panel, setPanel] = useState<'none' | 'time' | 'cancel'>('none')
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
  const clock = new Intl.DateTimeFormat(lang, { hour: '2-digit', minute: '2-digit' })
  const reason = REASONS.find(([code]) => code === interview.reason)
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
    <article className="card stack" aria-label={interview.pseudonym}>
      <div className="row">
        <span className="mono big">{interview.pseudonym}</span>
        <span className="chip neutral">{t('interviews.number', { id: number(interview.id) })}</span>
        <span className={chip}>{t(stateKey)}</span>
        {reason && <span className="chip neutral">{t(`approvals.reason.${reason[1]}` as TextKey)}</span>}
        <Link
          className="btn ghost compact push-right"
          to={`/candidate/${encodeURIComponent(interview.pseudonym)}`}
          aria-label={t('approvals.card.open', { pseudonym: interview.pseudonym })}
        >
          {t('approvals.card.link')}
        </Link>
      </div>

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

      {panel === 'time' && (
        <form className="stack rule-top" onSubmit={(event) => void submit(event)} aria-labelledby={`time-${interview.id}`}>
          <h2 id={`time-${interview.id}`} className="h2">
            {t('interviews.form.title', { pseudonym: interview.pseudonym })}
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
            <label className="field">
              <span className="field-label">{t('approvals.new.start')}</span>
              <input
                className="text-input"
                type="datetime-local"
                value={form.start}
                required
                onChange={(event) => setForm({ ...form, start: event.target.value })}
              />
            </label>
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

      {panel === 'cancel' && (
        <div className="stack rule-top" role="group" aria-label={t('interviews.cancel')}>
          <p>{t('interviews.cancel.question', { pseudonym: interview.pseudonym })}</p>
          <div className="row">
            <button
              type="button"
              className="btn danger"
              disabled={busy}
              onClick={() => void onCancel().then((done) => done && setPanel('none'))}
            >
              {busy ? t('approvals.new.busy') : t('interviews.cancel.confirm')}
            </button>
            <button type="button" className="btn ghost" disabled={busy} onClick={() => setPanel('none')}>
              {t('interviews.cancel.back')}
            </button>
          </div>
        </div>
      )}

      {!waiting && panel === 'none' && (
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

export function Interviews({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const { t, lang } = useI18n()
  const { hasToken, forget } = useAuth()
  // A change is asked in the name of the person picked in the top bar.
  const asker = useTeam().me?.name
  const [interviews, setInterviews] = useState<Interview[] | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [notice, setNotice] = useState<Notice>(null)
  const [gateMessage, setGateMessage] = useState<TextKey | null>(null)
  // The week on show (null until the list is here) and the meeting picked.
  const [schedule, setSchedule] = useSchedule(api)
  const [savingHours, setSavingHours] = useState(false)
  const [week, setWeek] = useState<Date | null>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  // The date (YYYY-MM-DD) of the special day picked on the calendar.
  const [pickedDay, setPickedDay] = useState<string | null>(null)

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
      setNotice({ kind: 'ok', text: t(done, { pseudonym: interview.pseudonym }) })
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
  // its steps stay in the approval queue and the audit log.
  const live = interviews?.filter((i) => i.state !== 'cancelled') ?? null
  const selected = live?.find((i) => i.id === selectedId) ?? null

  return (
    <div className="stack-lg">
      <div className="stack">
        <h1 className="h1">{t('interviews.title')}</h1>
        <p className="lead">{t('interviews.intro')}</p>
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
          {schedule && <ScheduleEditor schedule={schedule} busy={savingHours} onSave={saveHours} />}
          {schedule && (
            <SpecialDays
              busy={savingHours}
              onPut={(day: SpecialDay) => changeDays(() => api.putSpecialDay(day), 'interviews.days.done')}
            />
          )}
          {live === null || interviews === null || week === null ? (
            <p className="muted">{t('interviews.loading')}</p>
          ) : (
            <>
              {/* The calendar is always there, empty too: the working hours,
                  the lunch break and the days off are on it. Above it, why
                  it holds no interview: none was sent, or every one sent was
                  cancelled ("none sent yet" would then be wrong). */}
              {live.length === 0 && (
                <p className="muted">
                  {t(interviews.length > 0 ? 'interviews.allCancelled' : 'interviews.empty')}
                </p>
              )}
              <WeekCalendar
                interviews={live}
                week={week}
                selectedId={selectedId}
                onSelect={(id) => setSelectedId(id === selectedId ? null : id)}
                onWeek={setWeek}
                onDay={(day) => setPickedDay(day.day)}
                schedule={schedule}
              />
              {pickedDay && schedule?.special_days.find((d) => d.day === pickedDay) && (
                <SpecialDayCard
                  day={schedule.special_days.find((d) => d.day === pickedDay)!}
                  busy={savingHours}
                  onDelete={(day) => changeDays(() => api.deleteSpecialDay(day), 'interviews.days.removed')}
                  onClose={() => setPickedDay(null)}
                />
              )}
              {selected ? (
                <InterviewCard
                  api={api}
                  key={selected.id}
                  interview={selected}
                  schedule={schedule}
                  busy={busyId === selected.id}
                  onReschedule={(input) =>
                    change(
                      selected,
                      () => api.requestReschedule(selected.id, { ...input, requested_by: asker }),
                      'interviews.done.reschedule',
                    )
                  }
                  onCancel={() =>
                    change(selected, () => api.requestCancel(selected.id, asker), 'interviews.done.cancel')
                  }
                  onOpenRoom={() => openRoom(selected)}
                />
              ) : (
                live.length > 0 && <p className="muted">{t('interviews.cal.pick')}</p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
