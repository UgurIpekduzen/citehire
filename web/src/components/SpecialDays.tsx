import { useState, type FormEvent } from 'react'
import type { SpecialDay } from '../api/client'
import { useI18n } from '../i18n/context'
import { specialName } from '../lib/week'

// What the form holds: a day of the person's own (never official).
type NewDay = Omit<SpecialDay, 'official'>
const EMPTY: NewDay = { day: '', name: '', kind: 'holiday', ends_at: null }

// A way to add a holiday or a short day of one's own (a bridge day, a company
// holiday, an extra half day). The official holidays are not listed here:
// they show on the calendar when their day comes and are locked.
export function SpecialDays({ busy, onPut }: { busy: boolean; onPut: (day: SpecialDay) => Promise<boolean> }) {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState<NewDay>(EMPTY)

  async function submit(event: FormEvent) {
    event.preventDefault()
    const done = await onPut({ ...form, ends_at: form.kind === 'short' ? form.ends_at : null, official: false })
    if (done) {
      setForm(EMPTY)
      setOpen(false)
    }
  }

  return (
    <section className="card stack" aria-labelledby="days-title">
      <div className="row">
        <h2 id="days-title" className="h2">
          {t('interviews.days.title')}
        </h2>
        {!open && (
          <button type="button" className="btn ghost compact push-right" onClick={() => setOpen(true)}>
            {t('interviews.days.open')}
          </button>
        )}
      </div>
      <p className="muted small">{t('interviews.days.note')}</p>
      {open && (
        <form className="stack rule-top" onSubmit={(event) => void submit(event)} aria-label={t('interviews.days.add')}>
          <div className="grid-form">
            <label className="field">
              <span className="field-label">{t('interviews.days.date')}</span>
              <input
                className="text-input"
                type="date"
                value={form.day}
                required
                onChange={(event) => setForm({ ...form, day: event.target.value })}
              />
            </label>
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
              <label className="field">
                <span className="field-label">{t('interviews.days.ends')}</span>
                <input
                  className="text-input"
                  type="time"
                  value={form.ends_at ?? ''}
                  required
                  onChange={(event) => setForm({ ...form, ends_at: event.target.value })}
                />
              </label>
            )}
          </div>
          <div className="row">
            <button type="submit" className="btn primary compact" disabled={busy}>
              {t('interviews.days.add')}
            </button>
            <button type="button" className="btn ghost compact" disabled={busy} onClick={() => setOpen(false)}>
              {t('interviews.form.back')}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}

// The special day picked on the calendar: what it is, and a remove button
// when it is the person's own. An official day shows its lock instead.
export function SpecialDayCard({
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
    <article className="card stack" aria-label={specialName(day, lang)}>
      <div className="row">
        <span className="strong" translate="no">
          {specialName(day, lang)}
        </span>
        <span className={day.kind === 'holiday' ? 'chip bad' : 'chip warn'}>
          {day.kind === 'holiday'
            ? t('interviews.days.holiday')
            : t('interviews.days.short', { time: day.ends_at ?? '' })}
        </span>
        {day.official && <span className="chip neutral">{t('interviews.days.official')}</span>}
        <button type="button" className="btn ghost compact push-right" onClick={onClose}>
          {t('interviews.days.close')}
        </button>
      </div>
      <p>{date.format(new Date(`${day.day}T00:00:00`))}</p>
      {day.official ? (
        <p className="muted small">{t('interviews.days.officialNote')}</p>
      ) : (
        <div className="row">
          <button
            type="button"
            className="btn ghost compact"
            disabled={busy}
            aria-label={t('interviews.days.remove', { name: specialName(day, lang) })}
            onClick={() => void onDelete(day.day).then((done) => done && onClose())}
          >
            {t('interviews.days.removeShort')}
          </button>
        </div>
      )}
    </article>
  )
}
