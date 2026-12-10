import { useState } from 'react'
import type { Interview, Schedule, SpecialDay } from '../api/client'
import { useI18n } from '../i18n/context'
import { whoOf } from '../lib/who'
import { addDays, CAL_PAD, dayKey, HOUR_PX, hourRange, layoutDay, minutesOf, sameDay, specialName, startOfWeek, type Span } from '../lib/week'
import type { TextKey } from '../locales'

// The page gives only the interviews that will take place: a cancelled one
// is not drawn. One whose time is over is done.
function stateOf(interview: Interview, now: Date): 'waiting' | 'done' | 'scheduled' {
  if (interview.open_change) return 'waiting'
  const end = Date.parse(interview.starts_at) + interview.minutes * 60_000
  return end < now.getTime() ? 'done' : 'scheduled'
}

// The vertical place of a stretch of the day, from minute `from` to `to`
// (minutes from midnight), on a grid that starts at hour `first`. A stretch
// left of the grid's first hour is cut off.
function band(from: number, to: number, first: number): { top: number; height: number } {
  const top = Math.max(from - first * 60, 0)
  const bottom = Math.max(to - first * 60, 0)
  return { top: (top / 60) * HOUR_PX, height: ((bottom - top) / 60) * HOUR_PX }
}

// What is not open on one day, as gray bands: the whole day for a day off or
// a holiday, otherwise before the day, after it (or after a short day's end)
// and the lunch break.
function DayBands({
  schedule,
  day,
  first,
  last,
  lunch,
}: {
  schedule: Schedule
  day: Date
  first: number
  last: number
  lunch: string
}) {
  const special = schedule.special_days.find((d) => d.day === dayKey(day))
  const weekday = ((day.getDay() + 6) % 7) + 1
  const whole = band(0, last * 60, first)
  if (special?.kind === 'holiday' || !schedule.work_days.includes(weekday)) {
    return <span className={special?.kind === 'holiday' ? 'cal-off holiday' : 'cal-off'} style={whole} aria-hidden="true" />
  }
  const closing = special?.ends_at ? Math.min(minutesOf(special.ends_at), minutesOf(schedule.work_end)) : minutesOf(schedule.work_end)
  return (
    <>
      <span className="cal-off" style={band(0, minutesOf(schedule.work_start), first)} aria-hidden="true" />
      <span className="cal-off" style={band(closing, last * 60, first)} aria-hidden="true" />
      <span
        className="cal-off cal-lunch"
        style={band(minutesOf(schedule.lunch_start), minutesOf(schedule.lunch_end), first)}
        aria-hidden="true"
        data-tip={lunch}
      />
    </>
  )
}

// The week as a grid of days and hours, like a calendar program. It only
// shows and selects: the page opens a box beside the meeting picked.
// The least height (px) that holds a meeting's two lines, the candidate over
// the time range; a shorter meeting (under about 40 minutes) gets one line,
// the candidate and its start: two lines were cut in half (2026-12-06).
const TWO_LINES_PX = 32
// The least height that holds a third line, the job title of the posting:
// a meeting of an hour or more (46 px).
const THREE_LINES_PX = 46
// How many overlapping meetings are drawn side by side; the rest of a crowded
// group is reached through a "+N" button that lists the day.
const LANES_SHOWN = 3

export function WeekCalendar({
  interviews,
  week,
  selectedId,
  onSelect,
  onDay,
  onWeek,
  schedule,
}: {
  interviews: Interview[]
  week: Date
  selectedId: number | null
  // Called with the meeting picked and the element it is drawn as, which
  // the box that shows the meeting opens beside.
  onSelect: (id: number, anchor: HTMLElement) => void
  // Called with the special day whose name in a day's header is clicked.
  onDay: (day: SpecialDay, anchor: HTMLElement) => void
  onWeek: (monday: Date) => void
  // The working day to mark; none until the server has answered.
  schedule: Schedule | null
}) {
  const { t, lang, number } = useI18n()
  // Read once: what counts as today does not change while the screen is open.
  const [today] = useState(() => new Date())
  const [openDay, setOpenDay] = useState<string | null>(null)
  const days = Array.from({ length: 7 }, (_, i) => addDays(week, i))

  const spans: (Span & { interview: Interview })[] = interviews
    .map((interview) => {
      const start = new Date(interview.starts_at)
      return { id: interview.id, start, end: new Date(start.getTime() + interview.minutes * 60_000), interview }
    })
    .filter((s) => days.some((day) => sameDay(day, s.start)))
  const base: [number, number] | undefined = schedule
    ? [Math.floor(minutesOf(schedule.work_start) / 60), Math.ceil(minutesOf(schedule.work_end) / 60)]
    : undefined
  const [first, last] = hourRange(spans, base)
  const hours = Array.from({ length: last - first }, (_, i) => first + i)

  const weekday = new Intl.DateTimeFormat(lang, { weekday: 'short' })
  const dayNumber = new Intl.DateTimeFormat(lang, { day: 'numeric' })
  const title = new Intl.DateTimeFormat(lang, { month: 'long', year: 'numeric' })
  // No leading zero ('9:00 AM'): the short form that still fits a narrow
  // column and the hour column.
  const clock = new Intl.DateTimeFormat(lang, { hour: '2-digit', hourCycle: 'h23', minute: '2-digit' })
  const hourLabel = (hour: number) => clock.format(new Date(2000, 0, 1, hour))

  return (
    <section className="cal" aria-label={t('interviews.cal.label')}>
      <div className="row cal-bar">
        <button type="button" className="btn ghost compact" onClick={() => onWeek(startOfWeek(new Date()))}>
          {t('interviews.cal.today')}
        </button>
        <button
          type="button"
          className="btn ghost compact"
          aria-label={t('interviews.cal.prev')}
          onClick={() => onWeek(addDays(week, -7))}
        >
          ‹
        </button>
        <button
          type="button"
          className="btn ghost compact"
          aria-label={t('interviews.cal.next')}
          onClick={() => onWeek(addDays(week, 7))}
        >
          ›
        </button>
        <h2 className="h2 cal-title">{title.format(addDays(week, 3))}</h2>
        {/* How many meetings the week on show holds, read with its month. */}
        <span className="chip neutral cal-count">
          {spans.length === 0 ? t('interviews.cal.empty') : t('interviews.cal.count', { count: number(spans.length) })}
        </span>
      </div>

      <div className="cal-scroll">
        <div className="cal-grid">
          <div className="cal-head cal-corner" />
          {days.map((day) => {
            const special = schedule?.special_days.find((d) => d.day === dayKey(day))
            return (
              <div key={day.toISOString()} className={sameDay(day, today) ? 'cal-head today' : 'cal-head'}>
                <span className="small muted">{weekday.format(day)}</span>
                <span className="cal-daynum">{dayNumber.format(day)}</span>
                {special ? (
                  <button
                    type="button"
                    className={`cal-dayname small ${special.kind}`}
                    translate="no"
                    data-tip={specialName(special, lang)}
                    onClick={(event) => onDay(special, event.currentTarget)}
                  >
                    {specialName(special, lang)}
                  </button>
                ) : (
                  <span className="cal-dayname small"> </span>
                )}
              </div>
            )
          })}

          {/* An empty week says so over its days, in the morning's hours
              rather than over the lunch break. */}
          {spans.length === 0 && (
            <p className="cal-empty muted" style={{ top: CAL_PAD + HOUR_PX / 2 }}>
              {t('interviews.cal.none')}
            </p>
          )}

          <div className="cal-hours" style={{ height: hours.length * HOUR_PX + CAL_PAD }}>
            <div className="cal-inner" style={{ top: CAL_PAD }}>
              {hours.map((hour, i) => (
                <span key={hour} className="cal-hour small muted" style={{ top: i * HOUR_PX }}>
                  {hourLabel(hour)}
                </span>
              ))}
            </div>
          </div>

          {days.map((day) => (
            <div
              key={day.toISOString()}
              className={sameDay(day, today) ? 'cal-day today' : 'cal-day'}
              style={{ height: hours.length * HOUR_PX + CAL_PAD }}
              role="group"
              aria-label={new Intl.DateTimeFormat(lang, { weekday: 'long', day: 'numeric', month: 'long' }).format(day)}
            >
              <div className="cal-inner" style={{ top: CAL_PAD }}>
              {schedule && <DayBands schedule={schedule} day={day} first={first} last={last} lunch={t('interviews.cal.lunch')} />}
              {hours.map((hour, i) => (
                <span key={hour} className="cal-line" style={{ top: i * HOUR_PX }} aria-hidden="true" />
              ))}
              {(() => {
                const placed = layoutDay(spans, day, first)
                const hidden = placed.filter((item) => item.lane >= LANES_SHOWN)
                return (
                  <>
                    {placed
                      .filter((item) => item.lane < LANES_SHOWN)
                      .map((item) => {
                        const found = spans.find((s) => s.id === item.id)!.interview
                        const state = stateOf(found, today)
                        const stateKey = `interviews.state.${state}` as TextKey
                        const range = t('approvals.time.value', {
                          from: clock.format(item.start),
                          to: clock.format(item.end),
                        })
                        // A crowded group leaves the last quarter for "+N".
                        const lanes = item.lanes > LANES_SHOWN ? LANES_SHOWN + 1 : item.lanes
                        const height = (item.height / 60) * HOUR_PX - 2
                        const oneLine = height < TWO_LINES_PX
                        return (
                          <button
                            key={item.id}
                            type="button"
                            className={`cal-event ${state}${oneLine ? ' one-line' : ''}${selectedId === item.id ? ' selected' : ''}`}
                            style={{
                              top: (item.top / 60) * HOUR_PX,
                              height,
                              left: `${(item.lane / lanes) * 100}%`,
                              width: `${100 / lanes}%`,
                            }}
                            data-tip={t('interviews.cal.tip', { who: whoOf(found), range })}
                            aria-pressed={selectedId === item.id}
                            data-interview={item.id}
                            aria-label={t('interviews.cal.event', {
                              who: whoOf(found),
                              range,
                              state: t(stateKey),
                            })}
                            onClick={(event) => onSelect(item.id, event.currentTarget)}
                          >
                            {/* A code is set in the monospace face, a name is not. */}
                            <span className={found.name ? 'cal-line1 strong' : 'cal-line1 mono strong'}>{whoOf(found)}</span>
                            <span className="cal-line2 small">{oneLine ? clock.format(item.start) : range}</span>
                            {found.posting_title && height >= THREE_LINES_PX && (
                              <span className="cal-line3 small">{found.posting_title}</span>
                            )}
                          </button>
                        )
                      })}
                    {hidden.length > 0 && (
                      <button
                        type="button"
                        className="cal-more"
                        style={{
                          top: (Math.min(...hidden.map((h) => h.top)) / 60) * HOUR_PX,
                          left: `${(LANES_SHOWN / (LANES_SHOWN + 1)) * 100}%`,
                          width: `${100 / (LANES_SHOWN + 1)}%`,
                        }}
                        aria-expanded={openDay === day.toDateString()}
                        onClick={() => setOpenDay(openDay === day.toDateString() ? null : day.toDateString())}
                      >
                        {t('interviews.cal.more', { count: number(hidden.length) })}
                      </button>
                    )}
                  </>
                )
              })()}
              </div>
            </div>
          ))}
        </div>
      </div>

      {openDay && (
        <div className="row cal-daylist" role="group" aria-label={t('interviews.cal.dayList')}>
          {spans
            .filter((span) => span.start.toDateString() === openDay)
            .map((span) => (
              <button
                key={span.id}
                type="button"
                className={`btn ghost compact${selectedId === span.id ? ' selected' : ''}`}
                aria-pressed={selectedId === span.id}
                onClick={(event) => onSelect(span.id, event.currentTarget)}
              >
                {whoOf(span.interview)} · {clock.format(span.start)}
              </button>
            ))}
        </div>
      )}
    </section>
  )
}
