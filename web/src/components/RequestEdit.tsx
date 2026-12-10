// The window that changes an invitation still waiting in the approval
// queue: its time, its length and its place. The candidate, the kind and the
// language stay. Saving does not write over the request: the server closes
// it with a note and a new request waits in its place, so what the manager
// may already have read is kept as it was.
import { useId, useState, type FormEvent } from 'react'
import type { Api, Approval, RescheduleInput, Schedule } from '../api/client'
import { useI18n } from '../i18n/context'
import { isAddress } from '../lib/place'
import { localInput } from '../lib/week'
import { DateTimeField } from './DateField'
import { Modal } from './Modal'
import { OnlineChoice } from './OnlineChoice'
import { ScheduleHint } from './ScheduleHint'
import { SlotSuggestion } from './SlotSuggestion'

export function RequestEdit({
  api,
  approval,
  schedule,
  busy,
  onSave,
  onClose,
}: {
  api: Api
  approval: Approval
  schedule: Schedule | null
  busy: boolean
  // True when the new request is in the queue; false keeps the window open.
  onSave: (input: RescheduleInput) => Promise<boolean>
  onClose: () => void
}) {
  const { t } = useI18n()
  // Online meetings are on when our own meeting server is set (loading: yes).
  const available = schedule?.online_meetings !== false
  const titleId = useId()
  // Counts the refusals of the form, so it asks for a free time by itself.
  const [refused, setRefused] = useState(0)
  const [form, setForm] = useState({
    start: localInput(approval.starts_at),
    minutes: approval.minutes,
    // An online address is not typed text: it stays empty and the box stays
    // ticked, so the new request gets an address of its own.
    location: isAddress(approval.location) ? '' : approval.location,
    online: approval.location === '' || isAddress(approval.location),
  })

  async function submit(event: FormEvent) {
    event.preventDefault()
    const done = await onSave({
      starts_at: new Date(form.start).toISOString(),
      minutes: form.minutes,
      location: form.location,
      online: form.online && available,
    })
    if (done) onClose()
    else setRefused((n) => n + 1)
  }

  return (
    <Modal labelledBy={titleId} onClose={busy ? null : onClose} variant="wide">
      <form className="stack" onSubmit={(event) => void submit(event)} aria-labelledby={titleId}>
        <div className="row between window-head">
          <h2 id={titleId} className="h2">
            {t('approvals.edit.title', { pseudonym: approval.pseudonym })}
          </h2>
          <button
            type="button"
            className="icon-btn small window-tools"
            disabled={busy}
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
        <p className="muted small">{t('approvals.edit.note')}</p>
        <ScheduleHint schedule={schedule} />
        <SlotSuggestion
          api={api}
          start={form.start}
          minutes={form.minutes}
          interviewId={approval.id}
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
        <OnlineChoice checked={form.online} onChange={(value) => setForm({ ...form, online: value })} available={available} />
        <div className="row">
          <button type="submit" className="btn primary" disabled={busy}>
            {busy ? t('approvals.new.busy') : t('approvals.edit.submit')}
          </button>
          <button type="button" className="btn ghost" disabled={busy} onClick={onClose}>
            {t('interviews.form.back')}
          </button>
        </div>
      </form>
    </Modal>
  )
}
