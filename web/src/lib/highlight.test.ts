import { describe, expect, it } from 'vitest'
import { asInCv, locate, segments } from './highlight'

const CV = 'Backend developer.\nPython and SQL for 5 years.\nTrained models in PyTorch.'

describe('finding a quote in a CV', () => {
  it('finds it where it stands', () => {
    expect(locate(CV, 'Python and SQL for 5 years')).toEqual([19, 45])
  })

  it('ignores case and the shape of the white space', () => {
    expect(locate(CV, 'python   and\nsql FOR 5 years')).toEqual([19, 45])
    expect(locate('One  line\n\twith   gaps', 'one line with gaps')).not.toBeNull()
  })

  it('reads curly quotes as plain ones, as the server does', () => {
    expect(locate('She said “it works” today', 'said "it works" today')).not.toBeNull()
    expect(locate("It's fine", 'It’s fine')).not.toBeNull()
  })

  it('does not take the characters of a quote for a pattern', () => {
    expect(locate('C++ (5 years) [Go]', 'C++ (5 years) [Go]')).not.toBeNull()
    expect(locate('anything at all', '.*')).toBeNull()
  })

  it('finds nothing for a quote that is not there or is empty', () => {
    expect(locate(CV, 'Kubernetes')).toBeNull()
    expect(locate(CV, '   ')).toBeNull()
  })
})

describe('cutting a CV into marked stretches', () => {
  it('keeps the whole text, in order', () => {
    const parts = segments(CV, ['Python and SQL for 5 years', 'PyTorch'])
    expect(parts.map((p) => p.text).join('')).toBe(CV)
    expect(parts.filter((p) => p.marked.length > 0).map((p) => p.text)).toEqual([
      'Python and SQL for 5 years',
      'PyTorch',
    ])
  })

  it('marks nothing for quotes that are not found', () => {
    const parts = segments(CV, ['Kubernetes'])
    expect(parts).toEqual([{ text: CV, marked: [], left: false }])
  })

  it('lets overlapping quotes share a stretch', () => {
    const parts = segments('abcdef', ['abcd', 'cdef'])
    expect(parts.map((p) => [p.text, [...p.marked]])).toEqual([
      ['ab', [0]],
      ['cd', [0, 1]],
      ['ef', [1]],
    ])
  })

  it('marks the stretches the judge did not read', () => {
    const parts = segments('ab\nMarital status\ncd', ['cd'], [[3, 17]])
    expect(parts.map((p) => [p.text, p.left, [...p.marked]])).toEqual([
      ['ab\n', false, []],
      ['Marital status', true, []],
      ['\n', false, []],
      ['cd', false, [0]],
    ])
  })

  it('handles no quotes and no text', () => {
    expect(segments('text', [])).toEqual([{ text: 'text', marked: [], left: false }])
    expect(segments('', ['x'])).toEqual([])
  })
})

describe('asInCv', () => {
  const CV = 'Experience\n- Builds Python services.\n- Works with Postgres.\nEducation'

  it('gives a joined quote its CV lines back', () => {
    expect(asInCv(CV, 'Builds Python services. - Works with Postgres.')).toBe(
      'Builds Python services.\n- Works with Postgres.',
    )
  })

  it('gives a quote it cannot find as it came', () => {
    expect(asInCv(CV, 'Led a team of five')).toBe('Led a team of five')
  })
})
