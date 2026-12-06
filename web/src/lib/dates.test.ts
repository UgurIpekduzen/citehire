import { describe, expect, it } from 'vitest'
import { formatDay, monthGrid, parseDay, parseTime } from './dates'

describe('a day as a person types it', () => {
  it('reads the numbers in the order of the language', () => {
    expect(parseDay('09.12.2026', 'tr')).toBe('2026-12-09')
    expect(parseDay('12/09/2026', 'en')).toBe('2026-12-09')
    expect(parseDay('9.12.2026', 'tr')).toBe('2026-12-09')
  })

  it('takes the form YYYY-MM-DD in either language', () => {
    expect(parseDay('2026-12-09', 'tr')).toBe('2026-12-09')
    expect(parseDay('2026-12-09', 'en')).toBe('2026-12-09')
  })

  it('refuses a day that does not exist or is not a day', () => {
    expect(parseDay('31.04.2026', 'tr')).toBeNull()
    expect(parseDay('29.02.2027', 'tr')).toBeNull()
    expect(parseDay('09.12.26', 'tr')).toBeNull()
    expect(parseDay('tomorrow', 'en')).toBeNull()
    expect(parseDay('', 'en')).toBeNull()
  })

  it('writes a day in the numbers of the language', () => {
    expect(formatDay('2026-12-09', 'tr')).toBe('09.12.2026')
    expect(formatDay('2026-12-09', 'en')).toBe('12/09/2026')
  })
})

describe('a time as a person types it', () => {
  it('reads a 24-hour time in several shapes', () => {
    expect(parseTime('14:30')).toBe('14:30')
    expect(parseTime('14.30')).toBe('14:30')
    expect(parseTime('1430')).toBe('14:30')
    expect(parseTime('930')).toBe('09:30')
    expect(parseTime('9')).toBe('09:00')
  })

  it('refuses what is not a time', () => {
    expect(parseTime('24:00')).toBeNull()
    expect(parseTime('12:60')).toBeNull()
    expect(parseTime('2 PM')).toBeNull()
  })
})

describe('the grid of a month', () => {
  it('starts on the Monday on or before the first', () => {
    const grid = monthGrid(2026, 12)
    expect(grid).toHaveLength(42)
    expect(grid[0]).toBe('2026-11-30')
    expect(grid[1]).toBe('2026-12-01')
  })
})
