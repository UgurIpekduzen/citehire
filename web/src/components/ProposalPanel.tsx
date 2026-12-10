// The window of a new interview proposal, over the middle of the page: a
// candidate code, the kind of interview, a time, a length, a place or an
// online meeting, and the language of the letter. It only adds a proposal
// to the queue; nothing is sent before the hiring manager approves it
// there. The window asks the server for a free time once each time it
// opens (once the hours are known).
import { useEffect, useId, useState, type FormEvent } from 'react'
import type { Api, Approval, CvSummary, Schedule } from '../api/client'
import { useI18n } from '../i18n/context'
import { INTERVIEW_KINDS } from '../lib/interviewKinds'
import { localInput } from '../lib/week'
import type { TextKey } from '../locales'
import { Modal } from './Modal'
import { OnlineChoice } from './OnlineChoice'
import { ScheduleHint } from './ScheduleHint'
import { DateTimeField } from './DateField'
import { SlotSuggestion } from './SlotSuggestion'

// What the server asks for when nothing says otherwise (config.MIN_NOTICE_DAYS).
const DEFAULT_NOTICE_DAYS = 3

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

export function ProposalPanel({
  api,
  schedule,
  pool,
  candidate,
  posting = '',
  describe,
  onAdded,
  onClose,
}: {
  api: Api
  schedule: Schedule | null
  pool: readonly CvSummary[]
  // The candidate the panel opens with ('' for none).
  candidate: string
  // The posting the candidate's card was read for ('' for none). It goes
  // with the request only while the code is still that candidate's, so
  // the interview can say what position it is for.
  posting?: string
  // The text of a refusal, or null when the page has dealt with it (a key
  // the API no longer takes).
  describe: (error: unknown) => string | null
  // The proposal is in the queue; the page reads the queue again and closes.
  onAdded: (made: Approval) => Promise<void>
  onClose: () => void
}) {
  const { t, lang, number } = useI18n()
  const titleId = useId()
  // Online meetings are on when our own meeting server is set (loading: yes).
  const online = schedule?.online_meetings !== false
  const noticeDays = schedule?.min_notice_days ?? DEFAULT_NOTICE_DAYS
  const [form, setForm] = useState({
    pseudonym: candidate,
    reason: 'first interview',
    start: inDaysAtTen(DEFAULT_NOTICE_DAYS),
    minutes: 45,
    location: '',
    online: true,
    language: lang as string,
  })
  // The start the server suggested by itself when the panel opened (null
  // when none came or the person has typed another one since).
  const [auto, setAuto] = useState<string | null>(null)
  // Counts the refusals, so the time box asks for a free time by itself.
  const [refused, setRefused] = useState(0)
  const [adding, setAdding] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // The near copies of the chosen CV in the pool, read when the choice
  // changes: one person may stand there twice, and so be invited twice.
  const [same, setSame] = useState<{ pseudonym: string; codes: string[] }>({ pseudonym: '', codes: [] })

  useEffect(() => {
    if (form.pseudonym === '') return
    let current = true
    const chosen = form.pseudonym
    api
      .readSameCvs(chosen)
      .then((found) => {
        if (current) setSame({ pseudonym: chosen, codes: found.same_as })
      })
      // Without the answer the form only lacks the note.
      .catch(() => undefined)
    return () => {
      current = false
    }
  }, [api, form.pseudonym])
  const sameCodes = same.pseudonym === form.pseudonym ? same.codes : []

  // A new proposal gets a suggested time by itself: at least the notice
  // ahead, inside the working hours, clear of the lunch break, the holidays
  // and the other interviews. A person who has typed a start is not
  // overwritten, and a refusal or no answer leaves the wanted default.
  const ready = schedule !== null
  useEffect(() => {
    if (!ready) return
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
        setForm((was) =>
          was.start === inDaysAtTen(DEFAULT_NOTICE_DAYS) || was.start === inDaysAtTen(noticeDays)
            ? { ...was, start: local }
            : was,
        )
        setAuto(local)
      })
      .catch(() => {})
    return () => {
      current = false
    }
  }, [ready, api, noticeDays])

  async function add(event: FormEvent) {
    event.preventDefault()
    if (form.pseudonym === '') return
    setAdding(true)
    setError(null)
    try {
      const made = await api.requestApproval({
        pseudonym: form.pseudonym,
        reason: form.reason,
        starts_at: new Date(form.start).toISOString(),
        minutes: Number(form.minutes),
        location: form.location.trim(),
        online: form.online && online,
        language: form.language,
        requested_by: 'recruiter',
        posting_id: posting !== '' && form.pseudonym === candidate ? posting : undefined,
      })
      setAdding(false)
      await onAdded(made)
    } catch (failure) {
      setAdding(false)
      setError(describe(failure))
      setRefused((n) => n + 1)
    }
  }

  return (
    <Modal labelledBy={titleId} onClose={adding ? null : onClose} variant="wide" className="window-split">
      <form className="stack" onSubmit={(event) => void add(event)} aria-labelledby={titleId}>
        <div className="row between window-top">
          <h2 id={titleId} className="h2">
            {t('approvals.new.title')}
          </h2>
          <button
            type="button"
            className="icon-btn small"
            data-autofocus
            disabled={adding}
            aria-label={t('pool.dialog.close')}
            data-tip={t('pool.dialog.close')}
            onClick={onClose}
          >
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </div>
        <div className="window-body stack">
          <p className="muted small">{t('approvals.new.hint')}</p>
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
              {pool.some((cv) => cv.pseudonym === form.pseudonym && cv.identity === 'uncertain') && (
                <p className="notice bad" role="alert">
                  {t('approvals.new.uncertain')}
                </p>
              )}
              {sameCodes.length > 0 && (
                // The codes stand apart from the sentence, each whole: in the
                // text a code broke in two at its hyphen.
                <div className="notice warn stack tight" role="status">
                  <span>{t('approvals.new.same')}</span>
                  <span className="row tight">
                    {sameCodes.map((code) => (
                      <span key={code} className="chip neutral mono">
                        {code}
                      </span>
                    ))}
                  </span>
                </div>
              )}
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
                <select value={form.reason} onChange={(event) => setForm({ ...form, reason: event.target.value })}>
                  {INTERVIEW_KINDS.map(([code, key]) => (
                    <option key={code} value={code}>
                      {t(`approvals.reason.${key}` as TextKey)}
                    </option>
                  ))}
                </select>
              </label>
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
                <select value={form.language} onChange={(event) => setForm({ ...form, language: event.target.value })}>
                  <option value="tr">{t('approvals.lang.tr')}</option>
                  <option value="en">{t('approvals.lang.en')}</option>
                </select>
              </label>
            </div>
          )}
          {pool.length > 0 && (
            <OnlineChoice
              checked={form.online}
              onChange={(value) => setForm({ ...form, online: value })}
              available={online}
            />
          )}
          {error !== null && (
            <p className="notice bad" role="alert">
              {error}
            </p>
          )}
        </div>
        <div className="row end window-foot">
          <button type="button" className="btn ghost compact" disabled={adding} onClick={onClose}>
            {t('pool.identity.cancel')}
          </button>
          <button type="submit" className="btn primary compact" disabled={adding || pool.length === 0}>
            {adding ? t('approvals.new.busy') : t('approvals.new.submit')}
          </button>
        </div>
      </form>
    </Modal>
  )
}
