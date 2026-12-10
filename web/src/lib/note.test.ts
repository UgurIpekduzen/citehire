import { describe, expect, it } from 'vitest'
import { shownNotes } from './note'

describe('the notes of a judgement', () => {
  it('reads the warning with its two numbers', () => {
    expect(shownNotes('the years are stated apart from the thing: 11 of 15 years are shown with it')).toEqual([
      { key: 'candidate.note.apart', values: { have: '11', asked: '15' }, warning: true },
    ])
  })

  it('reads two notes joined together', () => {
    const got = shownNotes('met: the CV shows 2 years of 5; the quote was replaced with the line the years come from')
    expect(got.map((n) => ('key' in n ? n.key : n.raw))).toEqual(['candidate.note.short', 'candidate.note.yearsLine'])
  })

  it('reads a quote completed from its pieces', () => {
    expect(shownNotes('the quote was completed from its own pieces')).toMatchObject([
      { key: 'candidate.note.completed' },
    ])
  })

  it('shows a note it does not know as it came', () => {
    expect(shownNotes('something new')).toEqual([{ raw: 'something new' }])
  })

  it('shows nothing for an empty note', () => {
    expect(shownNotes('')).toEqual([])
  })
})
