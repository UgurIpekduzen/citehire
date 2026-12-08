import { describe, expect, it } from 'vitest'
import { bestStatus, units } from './alternatives'

describe('alternatives', () => {
  it('keeps each item alone and a group together', () => {
    const items = [
      { skill: 'Python', group: 'alt-1' },
      { skill: 'SQL', group: null },
      { skill: 'Go', group: 'alt-1' },
      { skill: 'Git' },
    ]
    expect(units(items).map((unit) => unit.map((i) => i.skill))).toEqual([
      ['Python', 'Go'],
      ['SQL'],
      ['Git'],
    ])
  })

  it('gives a group its best status', () => {
    expect(bestStatus(['not_met', 'met'])).toBe('met')
    expect(bestStatus(['not_met', 'unknown'])).toBe('unknown')
    expect(bestStatus(['not_met', 'partial'])).toBe('partial')
  })
})
