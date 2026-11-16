import { useState, type FormEvent } from 'react'
import type { Schedule, ScheduleInput } from '../api/client'
import { useI18n } from '../i18n/context'
import { weekdayNames } from '../lib/week'

const FIELDS = [
  ['work_start', 'interviews.hours.start'],
  ['work_end', 'interviews.hours.end'],
  ['lunch_start', 'interviews.hours.lunchStart'],
  ['lunch_end', 'interviews.hours.lunchEnd'],
] as const

// The zone names the browser knows, for the suggestions of the zone field;
// none when it cannot tell (the server still checks the name).
function zoneNames(): string[] {
  try {
    return Intl.supportedValuesOf('timeZone')
  } catch {
    return []
  }
}

// The working day and the lunch break, shown in one line and changed in a
// small form. The server checks the hours; a refusal comes back as a notice
// of the screen (onSave answers whether the hours were kept).
export function ScheduleEditor({
  schedule,
  busy,
  onSave,
}: {
  schedule: Schedule
  busy: boolean
  onSave: (input: ScheduleInput) => Promise<boolean>
}) {
  const { t, lang } = useI18n()
  const days = weekdayNames(lang)
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState<ScheduleInput>(schedule)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (await onSave(form)) setOpen(false)
  }

  return (
    <section className="card stack" aria-labelledby="hours-title">
      <div className="row">
        <h2 id="hours-title" className="h2">
          {t('interviews.hours.title')}
        </h2>
        <span className="muted small">
          {schedule.timezone
            ? t('interviews.hours.zone', { zone: schedule.timezone, offset: schedule.offset })
            : t('interviews.hours.zoneMachine', { offset: schedule.offset })}
        </span>
      </div>
      {!open ? (
        <>
          <div className="grid-form">
            {FIELDS.map(([name, label]) => (
              <div key={name} className="box">
                <span className="box-label">{t(label)}</span>
                <span className="box-text strong">{schedule[name]}</span>
              </div>
            ))}
          </div>
          <div className="row" role="group" aria-label={t('interviews.hours.days')}>
            {days.map((name, i) => (
              <span
                key={name}
                className={schedule.work_days.includes(i + 1) ? 'chip ok' : 'chip neutral'}
                aria-label={`${name}: ${t(schedule.work_days.includes(i + 1) ? 'interviews.hours.dayOn' : 'interviews.hours.dayOff')}`}
              >
                {name}
              </span>
            ))}
          </div>
          <div className="row">
            <button
              type="button"
              className="btn ghost compact"
              onClick={() => {
                setForm(schedule)
                setOpen(true)
              }}
            >
              {t('interviews.hours.edit')}
            </button>
          </div>
        </>
      ) : (
        <form className="stack rule-top" onSubmit={(event) => void submit(event)} aria-labelledby="hours-title">
          <div className="grid-form">
            {FIELDS.map(([name, label]) => (
              <label key={name} className="field">
                <span className="field-label">{t(label)}</span>
                <input
                  className="text-input"
                  type="time"
                  value={form[name]}
                  required
                  onChange={(event) => setForm({ ...form, [name]: event.target.value })}
                />
              </label>
            ))}
          </div>
          <label className="field">
            <span className="field-label">{t('interviews.hours.timezone')}</span>
            <input
              className="text-input"
              type="text"
              list="zone-names"
              maxLength={64}
              value={form.timezone}
              autoComplete="off"
              spellCheck={false}
              translate="no"
              onChange={(event) => setForm({ ...form, timezone: event.target.value.trim() })}
            />
            <datalist id="zone-names">
              {zoneNames().map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
          </label>
          <label className="field">
            <span className="field-label">{t('interviews.hours.country')}</span>
            <input
              className="text-input"
              type="text"
              maxLength={2}
              pattern="[A-Za-z]{2}"
              value={form.country}
              autoComplete="off"
              spellCheck={false}
              translate="no"
              required
              onChange={(event) => setForm({ ...form, country: event.target.value.trim().toUpperCase() })}
            />
          </label>
          <fieldset className="stack">
            <legend className="field-label">{t('interviews.hours.days')}</legend>
            <div className="row">
              {days.map((name, i) => (
                <label key={name} className="row">
                  <input
                    type="checkbox"
                    checked={form.work_days.includes(i + 1)}
                    onChange={(event) =>
                      setForm({
                        ...form,
                        work_days: event.target.checked
                          ? [...form.work_days, i + 1].sort()
                          : form.work_days.filter((d) => d !== i + 1),
                      })
                    }
                  />
                  <span>{name}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <p className="muted small">
            {t('interviews.hours.timezoneNote')} {t('interviews.hours.countryNote')} {t('interviews.hours.note')}
          </p>
          <div className="row">
            <button type="submit" className="btn primary" disabled={busy}>
              {busy ? t('approvals.new.busy') : t('interviews.hours.save')}
            </button>
            <button type="button" className="btn ghost" disabled={busy} onClick={() => setOpen(false)}>
              {t('interviews.form.back')}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
