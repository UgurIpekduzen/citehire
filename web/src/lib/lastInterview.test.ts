import { describe, expect, it } from 'vitest'
import type { Approval, Interview } from '../api/client'
import { lastInterview } from './lastInterview'

// Expectations written before the function: nothing gives "none"; a waiting
// invitation comes before what was sent; the latest invitation sent wins; a
// change that waits is named and opened; another candidate does not count.

const interview = (id: number, fields: Partial<Interview> = {}): Interview =>
  ({
    id,
    pseudonym: 'C-1',
    reason: 'first interview',
    starts_at: '2026-12-07T06:00:00Z',
    minutes: 45,
    state: 'scheduled',
    sent_at: `2026-12-0${id}T09:00:00Z`,
    open_change: null,
    ...fields,
  }) as Interview

const request = (id: number, fields: Partial<Approval> = {}): Approval =>
  ({ id, pseudonym: 'C-1', action: 'invitation', status: 'pending', sent: false, ...fields }) as Approval

describe('the interview line of a card', () => {
  it('says none when nothing was proposed', () => {
    expect(lastInterview([], [], 'C-1')).toEqual({ kind: 'none' })
  })

  it('puts a waiting invitation first', () => {
    const line = lastInterview([interview(1, { state: 'cancelled' })], [request(5)], 'C-1')
    expect(line).toMatchObject({ kind: 'waiting', earlier: 1 })
  })

  it('ignores a rejected invitation', () => {
    expect(lastInterview([], [request(5, { status: 'rejected' })], 'C-1')).toEqual({ kind: 'none' })
  })

  it('takes the latest invitation sent', () => {
    const line = lastInterview([interview(1), interview(3, { state: 'cancelled' })], [], 'C-1')
    expect(line).toMatchObject({ kind: 'interview', state: 'cancelled', request: 3, earlier: 1 })
  })

  it('opens the change that waits', () => {
    const change = request(9, { action: 'cancel', parent_id: 2 })
    const line = lastInterview([interview(2, { open_change: change })], [change], 'C-1')
    expect(line).toMatchObject({ kind: 'interview', state: 'change', request: 9 })
  })

  it('counts only the candidate asked for', () => {
    expect(lastInterview([interview(1, { pseudonym: 'C-2' })], [request(2, { pseudonym: 'C-2' })], 'C-1')).toEqual({
      kind: 'none',
    })
  })
})
