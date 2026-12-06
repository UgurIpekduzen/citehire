// Dates and times as a person types and reads them in the language of the
// screen, and as the API and the forms keep them (YYYY-MM-DD, HH:MM). The
// browser's own date and time boxes followed the browser's language, not the
// screen's: a Turkish screen showed "12/09/2026, 10:00 AM".

const PAD = (n: number) => String(n).padStart(2, '0')

// A day as YYYY-MM-DD from its three numbers; null for a day that does not
// exist (31 April, 29 February of a common year).
export function isoDay(year: number, month: number, day: number): string | null {
  const date = new Date(year, month - 1, day)
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null
  return `${year}-${PAD(month)}-${PAD(day)}`
}

// The order of day, month and year in the language's numeric date
// (Turkish: day, month, year; English: month, day, year).
export function dayOrder(lang: string): ('day' | 'month' | 'year')[] {
  return new Intl.DateTimeFormat(lang, { day: '2-digit', month: '2-digit', year: 'numeric' })
    .formatToParts(new Date(2026, 11, 9))
    .filter((part) => part.type === 'day' || part.type === 'month' || part.type === 'year')
    .map((part) => part.type as 'day' | 'month' | 'year')
}

// A YYYY-MM-DD day as the language writes it in numbers ("09.12.2026",
// "12/09/2026").
export function formatDay(iso: string, lang: string): string {
  const [year, month, day] = iso.split('-').map(Number)
  return new Intl.DateTimeFormat(lang, { day: '2-digit', month: '2-digit', year: 'numeric' }).format(
    new Date(year, month - 1, day),
  )
}

// What a person typed as a day, as YYYY-MM-DD: three numbers in the
// language's order with any marks between them, or the form YYYY-MM-DD
// itself. Null when it is not a day.
export function parseDay(text: string, lang: string): string | null {
  const trimmed = text.trim()
  const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(trimmed)
  if (iso) return isoDay(Number(iso[1]), Number(iso[2]), Number(iso[3]))
  const numbers = trimmed.match(/\d+/g)
  if (!numbers || numbers.length !== 3 || /[^\d\s./-]/.test(trimmed)) return null
  const parts: Record<string, number> = {}
  dayOrder(lang).forEach((name, i) => (parts[name] = Number(numbers[i])))
  if (String(parts.year).length !== 4) return null
  return isoDay(parts.year, parts.month, parts.day)
}

// What a person typed as a time, as HH:MM on a 24-hour clock: "14:30",
// "14.30", "1430", "930" and "9" all count. Null when it is not a time.
export function parseTime(text: string): string | null {
  const trimmed = text.trim()
  let hours: number
  let minutes: number
  const marked = /^(\d{1,2})[:.](\d{2})$/.exec(trimmed)
  if (marked) {
    hours = Number(marked[1])
    minutes = Number(marked[2])
  } else if (/^\d{1,4}$/.test(trimmed)) {
    const digits = trimmed.length <= 2 ? `${trimmed}00` : trimmed
    hours = Number(digits.slice(0, -2))
    minutes = Number(digits.slice(-2))
  } else {
    return null
  }
  if (hours > 23 || minutes > 59) return null
  return `${PAD(hours)}:${PAD(minutes)}`
}

// The times a person is offered in a time box: every quarter of an hour.
export const QUARTER_HOURS: string[] = Array.from({ length: 96 }, (_, i) => `${PAD(Math.floor(i / 4))}:${PAD((i % 4) * 15)}`)

// The 42 days of a month's grid (six weeks from the Monday on or before the
// first), as YYYY-MM-DD.
export function monthGrid(year: number, month: number): string[] {
  const first = new Date(year, month - 1, 1)
  const back = (first.getDay() + 6) % 7
  return Array.from({ length: 42 }, (_, i) => {
    const day = new Date(year, month - 1, 1 - back + i)
    return `${day.getFullYear()}-${PAD(day.getMonth() + 1)}-${PAD(day.getDate())}`
  })
}

// A YYYY-MM-DD day moved by a number of days.
export function addDaysIso(iso: string, days: number): string {
  const [year, month, day] = iso.split('-').map(Number)
  const date = new Date(year, month - 1, day + days)
  return `${date.getFullYear()}-${PAD(date.getMonth() + 1)}-${PAD(date.getDate())}`
}

// Today on the wall, as YYYY-MM-DD.
export function todayIso(): string {
  const now = new Date()
  return `${now.getFullYear()}-${PAD(now.getMonth() + 1)}-${PAD(now.getDate())}`
}
