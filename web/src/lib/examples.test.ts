import { describe, expect, it } from 'vitest'
import type { Judgement, Requirement } from '../api/client'
import { examples } from './examples'

function item(skill: string, status: Judgement['status'], importance: Judgement['importance'] = 'required', group: string | null = null): Judgement {
  return { skill, importance, group, status, quote: '', note: '' }
}

function requirement(skill: string, min_years: number | null = null): Requirement {
  return { skill, importance: 'required', min_years, quote: skill }
}

describe('examples', () => {
  it('asks about open requirements, required and unknown first', () => {
    const items = [
      item('Rust', 'unknown', 'preferred'),
      item('Go', 'partial'),
      item('Python', 'met'),
      item('Docker', 'unknown'),
    ]
    expect(examples(items, []).slice(0, 3)).toEqual([
      { kind: 'skill', skill: 'Docker' },
      { kind: 'skill', skill: 'Go' },
      { kind: 'skill', skill: 'Rust' },
    ])
  })

  it('names the years the posting asks for', () => {
    expect(examples([item('Python', 'partial')], [requirement('Python', 3)])[0]).toEqual({
      kind: 'years',
      skill: 'Python',
      years: 3,
    })
  })

  it('leaves out an alternative whose group is met', () => {
    const items = [item('React', 'met', 'required', 'g'), item('Vue', 'unknown', 'required', 'g')]
    expect(examples(items, [])).toEqual([0, 1, 2, 3].map((index) => ({ kind: 'fixed', index })))
  })

  it('fills the room left with general questions', () => {
    const found = examples([item('Go', 'unknown')], [])
    expect(found).toHaveLength(5)
    expect(found.slice(1).every((example) => example.kind === 'fixed')).toBe(true)
  })

  it('keeps to six examples', () => {
    const items = ['A', 'B', 'C', 'D', 'E', 'F', 'G'].map((skill) => item(skill, 'unknown'))
    expect(examples(items, []).every((example) => example.kind === 'skill')).toBe(true)
    expect(examples(items, [])).toHaveLength(6)
  })
})
