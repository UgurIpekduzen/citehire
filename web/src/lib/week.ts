// Week arithmetic and event layout for the interviews calendar. Plain
// functions, so the placement of a meeting is tested without a browser.

import type { SpecialDay } from '../api/client'

export const HOUR_PX = 48
// Space above the first hour line, so its label (centred on the line, like
// every other) has room under the day headers instead of touching them.
export const CAL_PAD = 14
const DAY_MS = 86_400_000

// A week starts on Monday (the working week of both interface languages).
export function startOfWeek(moment: Date): Date {
  const day = new Date(moment.getFullYear(), moment.getMonth(), moment.getDate())
  const back = (day.getDay() + 6) % 7
  day.setDate(day.getDate() - back)
  return day
}

export function addDays(day: Date, count: number): Date {
  const next = new Date(day.getFullYear(), day.getMonth(), day.getDate())
  next.setDate(next.getDate() + count)
  return next
}

export function sameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
}

export type Span = { id: number; start: Date; end: Date }

export type Placed = Span & {
  // Minutes from the first visible hour, and how long the block is.
  top: number
  height: number
  // Overlapping meetings of one day share the width: this one is in column
  // `lane` of `lanes`.
  lane: number
  lanes: number
}

// The meetings of one day with their lanes. A meeting that overlaps another
// takes the first lane that is free; a group of overlapping meetings shares
// the same lane count so their widths agree.
export function layoutDay(spans: Span[], day: Date, firstHour: number): Placed[] {
  const midnight = day.getTime()
  const sorted = spans
    .filter((s) => sameDay(s.start, day))
    .sort((a, b) => a.start.getTime() - b.start.getTime() || a.end.getTime() - b.end.getTime())
  const placed: Placed[] = []
  let group: Placed[] = []
  let groupEnd = 0
  const close = () => {
    const lanes = Math.max(0, ...group.map((p) => p.lane)) + 1
    for (const p of group) p.lanes = lanes
    group = []
  }
  for (const span of sorted) {
    if (group.length > 0 && span.start.getTime() >= groupEnd) close()
    const taken = new Set(group.filter((p) => p.end.getTime() > span.start.getTime()).map((p) => p.lane))
    let lane = 0
    while (taken.has(lane)) lane += 1
    // A meeting is clipped at midnight: the calendar draws one day at a time.
    const end = Math.min(span.end.getTime(), midnight + DAY_MS)
    const item: Placed = {
      ...span,
      top: (span.start.getTime() - midnight) / 60_000 - firstHour * 60,
      height: Math.max((end - span.start.getTime()) / 60_000, 15),
      lane,
      lanes: 1,
    }
    group.push(item)
    placed.push(item)
    groupEnd = Math.max(groupEnd, span.end.getTime())
  }
  close()
  return placed
}

// The hours the grid shows: the working day (8 to 19 unless told) widened to hold every
// meeting of the week, so nothing is cut off.
export function hourRange(spans: Span[], base: [number, number] = [8, 19]): [number, number] {
  let [first, last] = base
  for (const s of spans) {
    first = Math.min(first, s.start.getHours())
    const end = sameDay(s.start, s.end) ? s.end : addDays(s.start, 1)
    const hours = sameDay(s.start, s.end) ? end.getHours() + (end.getMinutes() > 0 ? 1 : 0) : 24
    last = Math.max(last, hours)
  }
  return [first, Math.min(last, 24)]
}

// "HH:MM" as minutes from midnight.
export function minutesOf(clock: string): number {
  const [hours, minutes] = clock.split(':').map(Number)
  return hours * 60 + minutes
}

// An offset in minutes written as UTC+03:00.
export function offsetText(minutes: number): string {
  const sign = minutes >= 0 ? '+' : '-'
  const rest = Math.abs(minutes)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `UTC${sign}${pad(Math.floor(rest / 60))}:${pad(rest % 60)}`
}

// The short names of the weekdays, Monday first, in the language given.
export function weekdayNames(lang: string): string[] {
  const names = new Intl.DateTimeFormat(lang, { weekday: 'short' })
  // 5 January 2026 is a Monday.
  return Array.from({ length: 7 }, (_, i) => names.format(new Date(2026, 0, 5 + i)))
}

// The working days in a few words: a run of three or more days as its first
// and last ("Mon–Fri"), shorter runs by name, runs joined by commas. Days
// are 1 (Monday) to 7; a run does not wrap from Sunday to Monday.
export function daysSummary(workDays: number[], names: string[]): string {
  const sorted = [...new Set(workDays)].sort((a, b) => a - b)
  const runs: number[][] = []
  for (const day of sorted) {
    const last = runs.at(-1)
    if (last && last.at(-1) === day - 1) last.push(day)
    else runs.push([day])
  }
  return runs
    .map((run) =>
      run.length >= 3 ? `${names[run[0] - 1]}–${names[run.at(-1)! - 1]}` : run.map((d) => names[d - 1]).join(', '),
    )
    .join(', ')
}

// A date as the API writes it, YYYY-MM-DD, from the day on the wall.
export function dayKey(day: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`
}

// A datetime-local field wants local time without a zone: YYYY-MM-DDTHH:mm.
export function localInput(iso: string): string {
  const day = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${dayKey(day)}T${pad(day.getHours())}:${pad(day.getMinutes())}`
}

// The name of a special day in the language of the screen: an official day
// has an English name when the package gave one; every other case shows the
// name as it was stored (the one a person typed, or the country's own).
export function specialName(day: SpecialDay, lang: string): string {
  return lang === 'en' && day.name_en ? day.name_en : day.name
}
