// The order of the approval queue: which requests a filter keeps, in which
// groups, and the steps of one interview. Pure functions over the list the
// API gave; nothing here reads or shows an identity value.
import type { Approval } from '../api/client'
import { latestEvents, type ApprovalEvent } from './events'

export type State = 'pending' | 'approved' | 'sent' | 'rejected'
export type Filter = State | 'all'

// The groups of the list, the ones a person still has to act on first.
export const STATES: readonly State[] = ['pending', 'approved', 'sent', 'rejected']

export function stateOf(approval: Approval): State {
  if (approval.sent) return 'sent'
  return approval.status
}

export function counts(approvals: readonly Approval[]): Record<State, number> {
  const out: Record<State, number> = { pending: 0, approved: 0, sent: 0, rejected: 0 }
  for (const approval of approvals) out[stateOf(approval)] += 1
  return out
}

/** The filter a page opens on: what waits for a decision, else what waits
 *  to be sent again, else everything. */
export function firstFilter(approvals: readonly Approval[]): Filter {
  const count = counts(approvals)
  if (count.pending > 0) return 'pending'
  if (count.approved > 0) return 'approved'
  return 'all'
}

// What still waits is ordered by its meeting, the nearest first; what is
// done, by its request, the newest first.
function byWaiting(a: Approval, b: Approval): number {
  return Date.parse(a.starts_at) - Date.parse(b.starts_at) || a.id - b.id
}

function byNewest(a: Approval, b: Approval): number {
  return b.id - a.id
}

export interface Group {
  state: State
  items: Approval[]
}

/** The groups the list shows for a filter and a typed code; a group with
 *  nothing in it is left out. The code matches anywhere in the candidate
 *  code, in any case. */
export function grouped(approvals: readonly Approval[], filter: Filter, query: string): Group[] {
  const wanted = query.trim().toUpperCase()
  return STATES.filter((state) => filter === 'all' || filter === state)
    .map((state) => ({
      state,
      items: approvals
        .filter((a) => stateOf(a) === state)
        .filter((a) => wanted === '' || a.pseudonym.toUpperCase().includes(wanted))
        .sort(state === 'pending' || state === 'approved' ? byWaiting : byNewest),
    }))
    .filter((group) => group.items.length > 0)
}

/** Every step of the interview a request belongs to (its invitation and
 *  each change asked for it), the oldest first. */
export function stepsOf(approvals: readonly Approval[], approval: Approval): ApprovalEvent[] {
  const root = approval.parent_id ?? approval.id
  const members = approvals.filter((a) => a.id === root || a.parent_id === root)
  return latestEvents(members, Infinity).reverse()
}

// How long the requests of a cancelled interview stay in the list after
// the cancellation was sent (decided 2026-12-03). They are only left out
// of the list and its counts: the records stay on the server, in the audit
// log and in the record audit, and a link to one still opens it.
export const KEEP_CANCELLED_DAYS = 30

/** When the cancellation of the interview a request belongs to was sent,
 *  or null when it was not cancelled (a cancel that waits counts as not). */
export function cancelledAt(approvals: readonly Approval[], approval: Approval): string | null {
  const root = approval.parent_id ?? approval.id
  const cancel = approvals.find(
    (a) => a.action === 'cancel' && a.parent_id === root && a.sent && a.completed_at !== null,
  )
  return cancel?.completed_at ?? null
}

/** The requests the list shows at a moment (milliseconds): every one but
 *  those of an interview whose cancellation went out more than
 *  KEEP_CANCELLED_DAYS days before. */
export function listed(approvals: readonly Approval[], now: number): Approval[] {
  const limit = now - KEEP_CANCELLED_DAYS * 86_400_000
  return approvals.filter((a) => {
    const at = cancelledAt(approvals, a)
    return at === null || Date.parse(at) >= limit
  })
}
