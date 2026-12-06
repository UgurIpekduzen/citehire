import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { SuggestField } from './SuggestField'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import {
  addDaysIso,
  dayOrder,
  formatDay,
  monthGrid,
  parseDay,
  parseTime,
  QUARTER_HOURS,
  todayIso,
} from '../lib/dates'
import { weekdayNames } from '../lib/week'

// The date and time boxes of the forms, in the screen's language and the
// theme. The browser's own boxes followed the browser's language (a Turkish
// screen showed "12/09/2026, 10:00 AM") and opened a system calendar the
// page could not style. A day is typed in the language's numbers or picked
// on a month grid; a time is typed on a 24-hour clock or picked from the
// quarter hours. The values stay as the forms kept them: YYYY-MM-DD, HH:MM
// and YYYY-MM-DDTHH:MM.

// The text a day box shows for a day, and the hint of an empty box.
function hintOf(lang: string, t: ReturnType<typeof useI18n>['t']): string {
  const sep = lang === 'tr' ? '.' : '/'
  return dayOrder(lang)
    .map((part) => t(`common.date.${part}` as TextKey))
    .join(sep)
}

// A month's grid of days that a person picks from. The arrow keys move a day
// or a week (into the next month too), Page Up and Page Down a month, Enter
// picks, Escape closes; the day the arrows are on is the one Tab reaches.
function MonthGrid({ value, onPick, onClose }: { value: string; onPick: (iso: string) => void; onClose: () => void }) {
  const { t, lang } = useI18n()
  const [focus, setFocus] = useState(value || todayIso())
  const [year, month] = focus.split('-').map(Number)
  const grid = useRef<HTMLDivElement>(null)
  const today = todayIso()
  const title = new Intl.DateTimeFormat(lang, { month: 'long', year: 'numeric' }).format(new Date(year, month - 1, 1))
  const long = new Intl.DateTimeFormat(lang, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
  // A month turned with the buttons keeps the focus on the button pressed.
  const byButton = useRef(false)

  // The day under the arrows takes the focus when the grid opens and when a
  // key moves it.
  useEffect(() => {
    if (byButton.current) {
      byButton.current = false
      return
    }
    grid.current?.querySelector<HTMLButtonElement>(`[data-day="${focus}"]`)?.focus()
  }, [focus])

  function turn(by: number) {
    byButton.current = true
    shiftMonth(by)
  }

  function shiftMonth(by: number) {
    const [y, m, d] = focus.split('-').map(Number)
    const last = new Date(y, m - 1 + by + 1, 0).getDate()
    const next = new Date(y, m - 1 + by, Math.min(d, last))
    setFocus(`${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, '0')}-${String(next.getDate()).padStart(2, '0')}`)
  }

  function onKey(event: KeyboardEvent<HTMLDivElement>) {
    const steps: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }
    if (event.key in steps) {
      event.preventDefault()
      setFocus(addDaysIso(focus, steps[event.key]))
    } else if (event.key === 'PageUp' || event.key === 'PageDown') {
      event.preventDefault()
      shiftMonth(event.key === 'PageUp' ? -1 : 1)
    } else if (event.key === 'Escape') {
      // Only the grid closes: a window around the form stays open.
      event.stopPropagation()
      onClose()
    }
  }

  return (
    <div className="date-pop" role="dialog" aria-label={t('common.date.pick')} onKeyDown={onKey}>
      <div className="row date-pop-bar">
        <button type="button" className="icon-btn small" aria-label={t('common.date.prev')} onClick={() => turn(-1)}>
          {'‹'}
        </button>
        <strong className="date-pop-title" aria-live="polite">
          {title}
        </strong>
        <button type="button" className="icon-btn small" aria-label={t('common.date.next')} onClick={() => turn(1)}>
          {'›'}
        </button>
      </div>
      <div ref={grid} className="date-grid" role="grid" aria-label={title}>
        <div role="row" className="date-row">
          {weekdayNames(lang).map((name) => (
            <span key={name} role="columnheader" className="date-head">
              {name}
            </span>
          ))}
        </div>
        {Array.from({ length: 6 }, (_, week) => (
          <div key={week} role="row" className="date-row">
            {monthGrid(year, month)
              .slice(week * 7, week * 7 + 7)
              .map((day) => {
                const [, m, d] = day.split('-').map(Number)
                const classes = ['date-day']
                if (m !== month) classes.push('other')
                if (day === today) classes.push('today')
                if (day === value) classes.push('picked')
                return (
                  <span key={day} role="gridcell" aria-selected={day === value}>
                    <button
                      type="button"
                      className={classes.join(' ')}
                      data-day={day}
                      tabIndex={day === focus ? 0 : -1}
                      aria-label={long.format(new Date(year, m - 1, d))}
                      onClick={() => onPick(day)}
                    >
                      {d}
                    </button>
                  </span>
                )
              })}
          </div>
        ))}
      </div>
    </div>
  )
}

// A box for a day: typed in the language's numbers ("09.12.2026") or the
// form YYYY-MM-DD, or picked on the month grid the button beside it opens.
// The value is YYYY-MM-DD, or empty while the text is not a day.
export function DateField({
  value,
  onChange,
  id,
  label,
  required,
}: {
  value: string
  onChange: (iso: string) => void
  id?: string
  // The box's name when no label stands beside it.
  label?: string
  required?: boolean
}) {
  const { t, lang } = useI18n()
  const [text, setText] = useState(value ? formatDay(value, lang) : '')
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLInputElement>(null)
  const opener = useRef<HTMLButtonElement>(null)

  // A value set from outside (a suggested time, a reset) or a new language
  // shows in the box; a half-typed day leaves the box alone. Adjusted while
  // drawing, the way React advises for state that follows a prop.
  const [seen, setSeen] = useState({ value, lang })
  if (seen.value !== value || seen.lang !== lang) {
    setSeen({ value, lang })
    if ((parseDay(text, lang) ?? '') !== value || seen.lang !== lang) setText(value ? formatDay(value, lang) : '')
  }

  // Text that is not a day is refused by the form, with the reason.
  useEffect(() => {
    box.current?.setCustomValidity(text.trim() && parseDay(text, lang) === null ? t('common.date.invalid') : '')
  }, [text, lang, t])

  return (
    <span className="date-field">
      <input
        ref={box}
        id={id}
        className="text-input"
        type="text"
        inputMode="numeric"
        autoComplete="off"
        placeholder={hintOf(lang, t)}
        aria-label={label}
        required={required}
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          onChange(parseDay(event.target.value, lang) ?? '')
        }}
        onBlur={() => {
          const day = parseDay(text, lang)
          if (day) setText(formatDay(day, lang))
        }}
      />
      <button
        ref={opener}
        type="button"
        className="date-open"
        aria-label={t('common.date.pick')}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" aria-hidden="true">
          <rect x="3" y="5" width="18" height="16" rx="2" />
          <path d="M3 10h18M8 3v4M16 3v4" />
        </svg>
      </button>
      {open && (
        <MonthGrid
          value={value}
          onPick={(day) => {
            onChange(day)
            setText(formatDay(day, lang))
            setOpen(false)
            opener.current?.focus()
          }}
          onClose={() => {
            setOpen(false)
            opener.current?.focus()
          }}
        />
      )}
    </span>
  )
}

// A box for a time of day on a 24-hour clock: typed ("14:30", "1430",
// "9") or picked from the quarter hours. The value is what is typed until
// the box is left, then the time it reads as (HH:MM).
export function TimeField({
  value,
  onChange,
  id,
  label,
  required,
}: {
  value: string
  onChange: (time: string) => void
  id?: string
  label?: string
  required?: boolean
}) {
  const { t } = useI18n()
  const box = useRef<HTMLInputElement>(null)

  useEffect(() => {
    box.current?.setCustomValidity(value.trim() && parseTime(value) === null ? t('common.time.invalid') : '')
  }, [value, t])

  return (
    <SuggestField
      ref={box}
      id={id}
      aria-label={label}
      className="text-input time-input"
      inputMode="numeric"
      placeholder={t('common.time.hint')}
      maxLength={5}
      required={required}
      value={value}
      onChange={onChange}
      options={QUARTER_HOURS}
      match="prefix"
      near={value || '09:00'}
      onBlur={() => {
        const time = parseTime(value)
        if (time && time !== value) onChange(time)
      }}
    />
  )
}

// A start: a day and a time side by side under one name. The value is
// YYYY-MM-DDTHH:MM, or empty while either part is not filled.
export function DateTimeField({
  value,
  onChange,
  label,
  required,
}: {
  value: string
  onChange: (local: string) => void
  label: string
  required?: boolean
}) {
  const { t } = useI18n()
  const labelId = useId()
  const [parts, setParts] = useState(() => split(value))

  // A start set from outside (a suggested time) fills both boxes; a start
  // being typed is left alone. Adjusted while drawing, as in DateField.
  const [seen, setSeen] = useState(value)
  if (seen !== value) {
    setSeen(value)
    if (join(parts) !== value) setParts(split(value))
  }

  function change(next: { day: string; time: string }) {
    setParts(next)
    onChange(join(next))
  }

  return (
    <div className="field" role="group" aria-labelledby={labelId}>
      <span id={labelId} className="field-label">
        {label}
      </span>
      <span className="date-time">
        <DateField value={parts.day} label={t('common.date.label')} required={required} onChange={(day) => change({ ...parts, day })} />
        <TimeField value={parts.time} label={t('common.time.label')} required={required} onChange={(time) => change({ ...parts, time })} />
      </span>
    </div>
  )
}

function split(local: string): { day: string; time: string } {
  const [day, time] = local.split('T')
  return { day: day ?? '', time: (time ?? '').slice(0, 5) }
}

function join(parts: { day: string; time: string }): string {
  const time = parseTime(parts.time)
  return parts.day && time ? `${parts.day}T${time}` : ''
}
