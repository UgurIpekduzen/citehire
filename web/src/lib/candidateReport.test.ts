import { describe, expect, it } from 'vitest'
import type { Card, EvaluationRecord, Posting } from '../api/client'
import { translate } from '../i18n/translate'
import { dictionaries, type TextKey } from '../locales'
import { candidateReport } from './candidateReport'

const posting: Posting = {
  posting_id: 'P-1',
  title: 'Backend Developer',
  text: '',
  requirements: [{ skill: 'Python', importance: 'required', min_years: 3, quote: '3+ years of Python' }],
  excluded: [],
  dropped: [],
  approved: true,
  weights: { coverage: 1, similarity: 0 },
} as unknown as Posting

const card: Card = {
  posting_id: 'P-1',
  title: 'Backend Developer',
  pseudonym: 'C-1A2B3C4D',
  rank: 1,
  pool_size: 4,
  score: 0.5,
  coverage: 0.5,
  similarity: 0.2,
  counts: { met: 1, partial: 0, not_met: 0, unknown: 1 },
  items: [
    { skill: 'Python', importance: 'required', status: 'met', quote: '<b>Python</b>\n[link](http://x)', note: '' },
    { skill: 'Docker', importance: 'required', status: 'met', quote: '', note: '' },
  ],
}

const record: EvaluationRecord = {
  judge: 'model@digest#v1',
  checks: [{ skill: 'Python', choice: 'partial', decided_by: 'Deniz', decided_at: '2026-12-01T10:00:00Z' }],
  requests: [
    {
      id: 7,
      action: 'invitation',
      status: 'rejected',
      requested_by: 'Deniz',
      requested_at: '2026-12-02T10:00:00Z',
      decided_by: 'Selin',
      decided_at: '2026-12-03T10:00:00Z',
      completed_at: null,
      starts_at: '2026-12-10T10:00:00Z',
    },
  ],
}

const words = {
  t: (key: TextKey, params?: Record<string, string | number>) => translate(dictionaries, 'en', key, params, true),
  number: (v: number) => String(v),
  lang: 'en' as const,
}
const made = (applicantsOnly = false) =>
  candidateReport(card, posting, record, words, { applicantsOnly, now: new Date('2026-12-08T10:00:00Z') })

describe('the evaluation record of a candidate', () => {
  it('names the candidate, the judge and what is asked', () => {
    const text = made()
    expect(text).toContain('C-1A2B3C4D')
    expect(text).toContain('model@digest#v1')
    expect(text).toContain('Years asked: 3')
  })

  it('says when the rank is among the applicants only', () => {
    expect(made()).not.toContain('among the people who applied')
    expect(made(true)).toContain('Rank 1 of 4 (among the people who applied)')
  })

  it('keeps a quote as plain text in an indented block', () => {
    expect(made()).toContain('    <b>Python</b>\n    [link](http://x)')
  })

  it('escapes a backslash before a sign of markup', () => {
    // A name with its own backslashes must not give a tag or a link.
    const hostile = { ...card, title: String.raw`\<img src=x\> \[pay\](http://x)` }
    const text = candidateReport(hostile, posting, record, words)
    expect(text).toContain(String.raw`\\\<img src=x\\\> \\\[pay\\\](http://x)`)
  })

  it('shows no claim that has no quote', () => {
    const docker = made().split('### Docker')[1]
    expect(docker).toContain('**Unknown**')
  })

  it('lists what people answered and decided', () => {
    const text = made()
    expect(text).toContain('Deniz answered about the years of “Python”')
    expect(text).toContain('Selin rejected request 7')
    expect(text).not.toContain('was carried out')
  })

  it('says so when nobody decided anything', () => {
    const empty = candidateReport(card, posting, { ...record, checks: [], requests: [] }, words)
    expect(empty).toContain('Nobody has answered or decided anything yet.')
  })
})
