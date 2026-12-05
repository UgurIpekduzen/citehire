import { describe, expect, it } from 'vitest'
import { addDays, daysSummary, hourRange, layoutDay, startOfWeek, type Span } from './week'

const at = (day: string, time: string) => new Date(`${day}T${time}:00`)
const span = (id: number, day: string, from: string, to: string): Span => ({
  id,
  start: at(day, from),
  end: at(day, to),
})

describe('the week', () => {
  it('starts on Monday, also from a Sunday', () => {
    expect(startOfWeek(at('2026-11-15', '10:00')).getDate()).toBe(9) // Sunday 15 Nov
    expect(startOfWeek(at('2026-11-09', '00:00')).getDate()).toBe(9)
    expect(startOfWeek(at('2026-11-12', '23:59')).getDate()).toBe(9)
  })

  it('adds days across a month end', () => {
    expect(addDays(at('2026-11-30', '10:00'), 1).getMonth()).toBe(11)
  })
})

describe('the layout of a day', () => {
  const day = at('2026-11-12', '00:00')

  it('places a meeting by its minutes from the first hour', () => {
    const [one] = layoutDay([span(1, '2026-11-12', '10:30', '11:15')], day, 8)
    expect(one.top).toBe(150)
    expect(one.height).toBe(45)
    expect([one.lane, one.lanes]).toEqual([0, 1])
  })

  it('puts overlapping meetings side by side and a later one alone', () => {
    const placed = layoutDay(
      [
        span(1, '2026-11-12', '10:00', '11:00'),
        span(2, '2026-11-12', '10:30', '11:30'),
        span(3, '2026-11-12', '14:00', '14:30'),
      ],
      day,
      8,
    )
    const byId = Object.fromEntries(placed.map((p) => [p.id, p]))
    expect([byId[1].lane, byId[1].lanes]).toEqual([0, 2])
    expect([byId[2].lane, byId[2].lanes]).toEqual([1, 2])
    expect([byId[3].lane, byId[3].lanes]).toEqual([0, 1])
  })

  it('leaves out the meetings of other days', () => {
    expect(layoutDay([span(1, '2026-11-13', '10:00', '11:00')], day, 8)).toEqual([])
  })
})

describe('the hours shown', () => {
  it('keeps 8 to 19 for a normal day', () => {
    expect(hourRange([span(1, '2026-11-12', '10:00', '11:00')])).toEqual([8, 19])
  })

  it('widens to hold an early and a late meeting', () => {
    expect(hourRange([span(1, '2026-11-12', '06:30', '07:00'), span(2, '2026-11-12', '20:00', '21:15')])).toEqual([6, 22])
  })
})

describe('the working days in a few words', () => {
  const names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

  it('gives a run of three or more days as its two ends', () => {
    expect(daysSummary([1, 2, 3, 4, 5], names)).toBe('Mon–Fri')
  })

  it('names short runs and joins runs with commas', () => {
    expect(daysSummary([1, 2, 4, 6, 7], names)).toBe('Mon, Tue, Thu, Sat, Sun')
    expect(daysSummary([5, 1, 2, 3], names)).toBe('Mon–Wed, Fri')
  })

  it('does not wrap from Sunday to Monday', () => {
    expect(daysSummary([7, 1, 2, 3], names)).toBe('Mon–Wed, Sun')
  })
})
