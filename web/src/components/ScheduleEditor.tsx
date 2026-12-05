import { useId, useState, type FormEvent } from 'react'
import type { Schedule, ScheduleInput } from '../api/client'
import { InfoTip } from './InfoTip'
import { useI18n } from '../i18n/context'
import { daysSummary, weekdayNames } from '../lib/week'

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

// The working schedule in one line above the calendar: the working day, the
// lunch break and the working days. It changes seldom, so it is a summary;
// the form opens from the calendar card's header.
export function ScheduleSummary({ schedule }: { schedule: Schedule }) {
  const { t, lang } = useI18n()
  const days = daysSummary(schedule.work_days, weekdayNames(lang))
  return (
    <div className="row">
      <span className="chip neutral">
        {t('interviews.hours.daySpan', { start: schedule.work_start, end: schedule.work_end })}
      </span>
      <span className="chip neutral">
        {t('interviews.hours.lunchSpan', { start: schedule.lunch_start, end: schedule.lunch_end })}
      </span>
      <span className="chip ok" aria-label={t('interviews.hours.daysOf', { days })}>
        {days}
      </span>
    </div>
  )
}

// The form of the working day, the lunch break, the zone, the country and
// the working days. The server checks the hours; a refusal comes back as a
// notice of the screen (onSave answers whether the hours were kept, and the
// form closes only then).
export function HoursForm({
  schedule,
  busy,
  onSave,
  onClose,
}: {
  schedule: Schedule
  busy: boolean
  onSave: (input: ScheduleInput) => Promise<boolean>
  onClose: () => void
}) {
  const { t, lang } = useI18n()
  const days = weekdayNames(lang)
  const [form, setForm] = useState<ScheduleInput>(schedule)
  const zoneId = useId()
  const countryId = useId()

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (await onSave(form)) onClose()
  }

  return (
    <section className="stack rule-top" aria-labelledby="hours-title">
      <h3 id="hours-title" className="h3">
        {t('interviews.hours.title')}
      </h3>
      <form className="stack" onSubmit={(event) => void submit(event)} aria-labelledby="hours-title">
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
        {/* What a field means is in an (i) beside its name, not in a block
            of text under the form. The label is beside the (i), not around
            it: a button inside a label would take the label's clicks. */}
        <div className="field">
          <span className="label-line">
            <label className="field-label" htmlFor={zoneId}>
              {t('interviews.hours.timezone')}
            </label>
            <InfoTip label={t('interviews.hours.timezone')}>{t('interviews.hours.timezoneNote')}</InfoTip>
          </span>
          <input
            id={zoneId}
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
        </div>
        <div className="field">
          <span className="label-line">
            <label className="field-label" htmlFor={countryId}>
              {t('interviews.hours.country')}
            </label>
            <InfoTip label={t('interviews.hours.country')}>{t('interviews.hours.countryNote')}</InfoTip>
          </span>
          <input
            id={countryId}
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
        </div>
        {/* The days are chips that switch on and off, as the summary shows
            them; each is still a checkbox for the keyboard and a reader. */}
        <fieldset className="field day-picks">
          <legend className="field-label">{t('interviews.hours.days')}</legend>
          <div className="row">
            {days.map((name, i) => (
              <label key={name} className={form.work_days.includes(i + 1) ? 'chip ok day-pick' : 'chip neutral day-pick'}>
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
        {/* This one stays on the page: it is what a save does. */}
        <p className="muted small">{t('interviews.hours.note')}</p>
        <div className="row">
          <button type="submit" className="btn primary" disabled={busy}>
            {busy ? t('approvals.new.busy') : t('interviews.hours.save')}
          </button>
          <button type="button" className="btn ghost" disabled={busy} onClick={onClose}>
            {t('interviews.form.back')}
          </button>
        </div>
      </form>
    </section>
  )
}
