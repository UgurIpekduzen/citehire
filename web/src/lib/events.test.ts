import { describe, expect, it } from 'vitest'
import type { Approval } from '../api/client'
import { latestEvents } from './events'

const approval = (
  id: number,
  requested_at: string,
  decided_at: string | null,
  completed_at: string | null,
): Approval =>
  ({
    id,
    requested_at,
    decided_at,
    completed_at,
    status: decided_at ? 'approved' : 'pending',
  }) as Approval

const shown = (list: Approval[], limit?: number) =>
  latestEvents(list, limit).map((event) => `${event.a.id} ${event.kind}`)

describe('the latest events', () => {
  it('lists the newest first', () => {
    const list = [
      approval(1, '2026-11-26T10:00:00Z', '2026-11-26T10:02:00Z', null),
      approval(2, '2026-11-26T10:01:00Z', null, null),
    ]
    expect(shown(list)).toEqual(['1 approved', '2 requested', '1 requested'])
  })

  it('keeps the order of the steps when their times are equal', () => {
    // A clock that stepped back: the record holds the earlier step's time.
    const same = '2026-11-26T10:00:00Z'
    expect(shown([approval(1, same, same, same)])).toEqual([
      '1 sent',
      '1 approved',
      '1 requested',
    ])
  })

  it('puts the later request first at one time', () => {
    const same = '2026-11-26T10:00:00Z'
    const list = [approval(1, same, null, null), approval(2, same, null, null)]
    expect(shown(list)).toEqual(['2 requested', '1 requested'])
  })

  it('keeps only as many as asked', () => {
    const same = '2026-11-26T10:00:00Z'
    expect(shown([approval(1, same, same, same)], 2)).toHaveLength(2)
  })
})
