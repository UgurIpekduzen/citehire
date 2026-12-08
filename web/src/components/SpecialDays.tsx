import { useId, useState, type FormEvent } from 'react'
import type { SpecialDay } from '../api/client'
import { useI18n } from '../i18n/context'
import { DateField, TimeField } from './DateField'
import { specialName } from '../lib/week'
import { InfoTip } from './InfoTip'

// What the form holds: a day of the person's own (never official).
type NewDay = Omit<SpecialDay, 'official'>
const EMPTY: NewDay = { day: '', name: '', kind: 'holiday', ends_at: null }

// A way to add a holiday or a short day of one's own (a bridge day, a company
// holiday, an extra half day), opened from the calendar card's header. The
// official holidays are not listed here: they show on the calendar when
// their day comes and are locked. The form closes once the day is kept.
export function SpecialDayForm({
  busy,
  onPut,
  onClose,
}: {
  busy: boolean
  onPut: (day: SpecialDay) => Promise<boolean>
  onClose: () => void
}) {
  const { t } = useI18n()
  const [form, setForm] = useState<NewDay>(EMPTY)
  const ids = useId()

  async function submit(event: FormEvent) {
    event.preventDefault()
    const done = await onPut({ ...form, ends_at: form.kind === 'short' ? form.ends_at : null, official: false })
    if (done) {
      setForm(EMPTY)
      onClose()
    }
  }

  return (
    <section className="stack rule-top" aria-labelledby="days-title">
      <div className="title-row tip-anchor">
        <h3 id="days-title" className="h3">
          {t('interviews.days.title')}
        </h3>
        <InfoTip label={t('interviews.days.title')}>{t('interviews.days.note')}</InfoTip>
      </div>
      <form className="stack" onSubmit={(event) => void submit(event)} aria-label={t('interviews.days.add')}>
        <div className="grid-form">
          {/* Labels beside the day and time boxes, not around them: each
              opens a picker, and a press in it must not reach the box. */}
          <div className="field">
            <label className="field-label" htmlFor={`${ids}-day`}>
              {t('interviews.days.date')}
            </label>
            <DateField id={`${ids}-day`} value={form.day} required onChange={(day) => setForm({ ...form, day })} />
          </div>
          <label className="field">
            <span className="field-label">{t('interviews.days.name')}</span>
            <input
              className="text-input"
              type="text"
              maxLength={60}
              value={form.name}
              required
              onChange={(event) => setForm({ ...form, name: event.target.value })}
            />
          </label>
          <label className="field">
            <span className="field-label">{t('interviews.days.kind')}</span>
            <select
              value={form.kind}
              onChange={(event) => setForm({ ...form, kind: event.target.value as SpecialDay['kind'] })}
            >
              <option value="holiday">{t('interviews.days.holiday')}</option>
              <option value="short">{t('interviews.days.shortKind')}</option>
            </select>
          </label>
          {form.kind === 'short' && (
            <div className="field">
              <label className="field-label" htmlFor={`${ids}-ends`}>
                {t('interviews.days.ends')}
              </label>
              <TimeField
                id={`${ids}-ends`}
                value={form.ends_at ?? ''}
                required
                onChange={(time) => setForm({ ...form, ends_at: time })}
              />
            </div>
          )}
        </div>
        <div className="row">
          <button type="submit" className="btn primary compact" disabled={busy}>
            {t('interviews.days.add')}
          </button>
          <button type="button" className="btn ghost compact" disabled={busy} onClick={onClose}>
            {t('interviews.form.back')}
          </button>
        </div>
      </form>
    </section>
  )
}

// What the box beside the calendar shows of a special day picked in a day's
// header: its name, date and kind, and a way to remove it unless it is an
// official day (those are locked).
export function SpecialDayPeek({
  day,
  busy,
  onDelete,
  onClose,
}: {
  day: SpecialDay
  busy: boolean
  onDelete: (day: string) => Promise<boolean>
  onClose: () => void
}) {
  const { t, lang } = useI18n()
  const date = new Intl.DateTimeFormat(lang, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })

  return (
    <div className="peek">
      <button type="button" className="peek-close" aria-label={t('interviews.days.close')} onClick={onClose}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" aria-hidden="true">
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </button>
      <div className="peek-head">
        <span className={`peek-mark ${day.kind}`} aria-hidden="true" />
        <div className="stack-xs">
          <h2 className="peek-title" translate="no">
            {specialName(day, lang)}
          </h2>
          <p className="peek-when">{date.format(new Date(`${day.day}T00:00:00`))}</p>
        </div>
      </div>
      <div className="row peek-chips">
        <span className={day.kind === 'holiday' ? 'chip bad' : 'chip warn'}>
          {day.kind === 'holiday'
            ? t('interviews.days.holiday')
            : t('interviews.days.short', { time: day.ends_at ?? '' })}
        </span>
        {day.official && <span className="chip neutral">{t('interviews.days.official')}</span>}
      </div>
      {day.official ? (
        <p className="muted small peek-text">{t('interviews.days.officialNote')}</p>
      ) : (
        <div className="peek-acts">
          <button
            type="button"
            className="btn ghost peek-cancel"
            disabled={busy}
            aria-label={t('interviews.days.remove', { name: specialName(day, lang) })}
            onClick={() => void onDelete(day.day).then((done) => done && onClose())}
          >
            {t('interviews.days.removeShort')}
          </button>
        </div>
      )}
    </div>
  )
}
