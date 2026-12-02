import { describe, expect, it } from 'vitest'
import type { CvSummary, IdentityStatus, Origin } from '../api/client'
import { DEFAULT_SORT, addedAt, nextSort, shownRows } from './poolOrder'

const at = (day: number): string => `2026-11-${String(day).padStart(2, '0')}T10:00:00+00:00`

function cv(
  pseudonym: string,
  { day, size = 100, identity = 'guessed', source = 'recruiter' }: {
    day: number | null
    size?: number
    identity?: IdentityStatus
    source?: Origin['source']
  },
): CvSummary {
  const origins: Origin[] =
    day === null ? [] : [{ source, posting_id: source === 'application' ? 'P-1' : '', added_at: at(day), consent: '' }]
  return { pseudonym, characters: size, origins, identity }
}

const POOL = [
  cv('C-AAAA0001', { day: 10, size: 300, identity: 'confirmed' }),
  cv('C-BBBB0002', { day: null, size: 50, identity: 'uncertain' }),
  cv('C-CCCC0003', { day: 20, size: 200, identity: 'uncertain', source: 'application' }),
  cv('C-DDDD0004', { day: 15, size: 100 }),
]
const codes = (rows: CvSummary[]) => rows.map((row) => row.pseudonym)

describe('the order of the pool', () => {
  it('puts the newest first and an undated CV last', () => {
    expect(codes(shownRows(POOL, DEFAULT_SORT, ''))).toEqual([
      'C-CCCC0003',
      'C-DDDD0004',
      'C-AAAA0001',
      'C-BBBB0002',
    ])
  })

  it('keeps an undated CV last when the oldest come first', () => {
    const rows = shownRows(POOL, { key: 'added', dir: 'asc' }, '')
    expect(codes(rows)).toEqual(['C-AAAA0001', 'C-DDDD0004', 'C-CCCC0003', 'C-BBBB0002'])
  })

  it('takes the earliest note as the time a CV came in', () => {
    const twice: CvSummary = {
      ...cv('C-EEEE0005', { day: 20 }),
      origins: [
        { source: 'application', posting_id: 'P-1', added_at: at(25), consent: '' },
        { source: 'recruiter', posting_id: '', added_at: at(3), consent: '' },
      ],
    }
    expect(addedAt(twice)).toBe(at(3))
    expect(addedAt(cv('C-1', { day: null }))).toBeNull()
  })

  it('sorts by size both ways', () => {
    expect(codes(shownRows(POOL, { key: 'size', dir: 'asc' }, ''))[0]).toBe('C-BBBB0002')
    expect(codes(shownRows(POOL, { key: 'size', dir: 'desc' }, ''))[0]).toBe('C-AAAA0001')
  })

  it('brings uncertain CVs first, newest first among them', () => {
    const rows = shownRows(POOL, { key: 'identity', dir: 'asc' }, '')
    expect(codes(rows)).toEqual(['C-CCCC0003', 'C-BBBB0002', 'C-DDDD0004', 'C-AAAA0001'])
  })

  it('brings applicants first on source', () => {
    expect(codes(shownRows(POOL, { key: 'source', dir: 'asc' }, ''))[0]).toBe('C-CCCC0003')
    expect(codes(shownRows(POOL, { key: 'source', dir: 'desc' }, ''))[0]).toBe('C-BBBB0002')
  })

  it('turns ascending, descending and back to the default', () => {
    let sort = nextSort(DEFAULT_SORT, 'size')
    expect(sort).toEqual({ key: 'size', dir: 'asc' })
    sort = nextSort(sort, 'size')
    expect(sort).toEqual({ key: 'size', dir: 'desc' })
    expect(nextSort(sort, 'size')).toEqual(DEFAULT_SORT)
  })

  it('turns between oldest and newest on the added column', () => {
    const oldest = nextSort(DEFAULT_SORT, 'added')
    expect(oldest).toEqual({ key: 'added', dir: 'asc' })
    expect(nextSort(oldest, 'added')).toEqual(DEFAULT_SORT)
  })

  it('finds a code in any case, with or without the prefix', () => {
    expect(codes(shownRows(POOL, DEFAULT_SORT, 'cccc'))).toEqual(['C-CCCC0003'])
    expect(codes(shownRows(POOL, DEFAULT_SORT, ' c-dd '))).toEqual(['C-DDDD0004'])
    expect(shownRows(POOL, DEFAULT_SORT, 'zz')).toEqual([])
  })

  it('leaves the list it was given as it was', () => {
    const before = codes(POOL)
    shownRows(POOL, { key: 'size', dir: 'asc' }, '')
    expect(codes(POOL)).toEqual(before)
  })
})
