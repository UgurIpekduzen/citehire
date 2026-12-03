import { describe, expect, it } from 'vitest'
import type { Approval } from '../api/client'
import { cancelledAt, counts, firstFilter, grouped, listed, stepsOf } from './queue'

// Expectations written before the functions: the groups go waiting,
// approved, sent, rejected; what waits is ordered by its meeting, the rest
// newest first; the code matches in any case; the steps of an interview
// hold its invitation and its changes, the oldest first.

const make = (id: number, fields: Partial<Approval> = {}): Approval =>
  ({
    id,
    pseudonym: `C-${1000 + id}`,
    action: 'invitation',
    status: 'pending',
    sent: false,
    parent_id: null,
    starts_at: `2026-12-${10 + id}T09:00:00Z`,
    requested_at: `2026-12-01T0${id}:00:00Z`,
    decided_at: null,
    completed_at: null,
    ...fields,
  }) as Approval

const SENT = { status: 'approved', sent: true, decided_at: '2026-12-02T10:00:00Z', completed_at: '2026-12-02T10:01:00Z' } as const

const ids = (groups: ReturnType<typeof grouped>) => groups.map((g) => [g.state, g.items.map((a) => a.id)])

describe('the groups of the approval queue', () => {
  const list = [
    make(1, SENT),
    make(2, { starts_at: '2026-12-20T09:00:00Z' }),
    make(3, { starts_at: '2026-12-15T09:00:00Z' }),
    make(4, SENT),
    make(5, { status: 'rejected', decided_at: '2026-12-02T10:00:00Z' }),
    make(6, { status: 'approved', decided_at: '2026-12-02T10:00:00Z' }),
  ]

  it('puts what waits first, the nearest meeting first', () => {
    expect(ids(grouped(list, 'all', ''))).toEqual([
      ['pending', [3, 2]],
      ['approved', [6]],
      ['sent', [4, 1]],
      ['rejected', [5]],
    ])
  })

  it('keeps one group for a filter', () => {
    expect(ids(grouped(list, 'sent', ''))).toEqual([['sent', [4, 1]]])
  })

  it('matches the code in any case and drops empty groups', () => {
    expect(ids(grouped(list, 'all', 'c-1004'))).toEqual([['sent', [4]]])
    expect(grouped(list, 'all', 'zz')).toEqual([])
  })

  it('counts each state', () => {
    expect(counts(list)).toEqual({ pending: 2, approved: 1, sent: 2, rejected: 1 })
  })

  it('opens on what waits, else on everything', () => {
    expect(firstFilter(list)).toBe('pending')
    expect(firstFilter([make(6, { status: 'approved' })])).toBe('approved')
    expect(firstFilter([make(1, SENT)])).toBe('all')
    expect(firstFilter([])).toBe('all')
  })
})

describe('the steps of an interview', () => {
  it('holds the invitation and its changes, oldest first', () => {
    const invitation = make(1, { ...SENT, completed_at: '2026-12-02T10:01:00Z' })
    const move = make(2, { action: 'reschedule', parent_id: 1, requested_at: '2026-12-03T08:00:00Z' })
    const other = make(3)
    const steps = stepsOf([invitation, move, other], move).map((e) => `${e.a.id} ${e.kind}`)
    expect(steps).toEqual(['1 requested', '1 approved', '1 sent', '2 requested'])
    expect(stepsOf([invitation, move, other], invitation)).toHaveLength(4)
  })
})

describe('a cancelled interview in the list', () => {
  const DAY = 86_400_000
  const now = Date.parse('2026-12-03T12:00:00Z')
  const sentAt = (days: number) => new Date(now - days * DAY).toISOString()
  // Interview 1: invited, moved, cancelled 31 days ago. Interview 4:
  // cancelled 29 days ago. Interview 7: its cancel still waits.
  const list = [
    make(1, SENT),
    make(2, { ...SENT, action: 'reschedule', parent_id: 1 }),
    make(3, { ...SENT, action: 'cancel', parent_id: 1, completed_at: sentAt(31) }),
    make(4, SENT),
    make(5, { ...SENT, action: 'cancel', parent_id: 4, completed_at: sentAt(29) }),
    make(6, { status: 'pending' }),
    make(7, SENT),
    make(8, { action: 'cancel', parent_id: 7 }),
  ]

  it('knows when each step of the interview was cancelled', () => {
    for (const id of [1, 2, 3]) expect(cancelledAt(list, list[id - 1])).toBe(sentAt(31))
    expect(cancelledAt(list, list[3])).toBe(sentAt(29))
  })

  it('counts a cancel that waits as no cancellation', () => {
    expect(cancelledAt(list, list[6])).toBeNull()
    expect(cancelledAt(list, list[7])).toBeNull()
    expect(cancelledAt(list, list[5])).toBeNull()
  })

  it('leaves out an interview cancelled 30 days before', () => {
    expect(listed(list, now).map((a) => a.id)).toEqual([4, 5, 6, 7, 8])
  })

  it('keeps one cancelled exactly 30 days before', () => {
    const edge = [make(1, SENT), make(2, { ...SENT, action: 'cancel', parent_id: 1, completed_at: sentAt(30) })]
    expect(listed(edge, now).map((a) => a.id)).toEqual([1, 2])
  })
})
