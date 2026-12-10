// The order of the approval queue: the groups of the requests loaded, and
// the steps of one interview. Pure functions over what the API gave; the
// filters, the counts and the 30 days of an old cancellation are decided
// on the server (GET /approvals/page). Nothing here reads or shows an
// identity value.
import type { Approval, ApprovalFilter, ApprovalState } from '../api/client'
import { latestEvents, type ApprovalEvent } from './events'

export type State = ApprovalState
export type Filter = ApprovalFilter

// The groups of the list, the ones a person still has to act on first.
export const STATES: readonly State[] = ['pending', 'approved', 'sent', 'rejected', 'edited']

export function stateOf(approval: Approval): State {
  if (approval.sent) return 'sent'
  // Closed by an edit, not turned down: a group of its own, as on the server.
  if (approval.status === 'rejected' && approval.replaced_by != null) return 'edited'
  return approval.status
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

/** When the cancellation of the interview a request belongs to was sent,
 *  or null when it was not cancelled (a cancel that waits counts as not). */
export function cancelledAt(approvals: readonly Approval[], approval: Approval): string | null {
  const root = approval.parent_id ?? approval.id
  const cancel = approvals.find(
    (a) => a.action === 'cancel' && a.parent_id === root && a.sent && a.completed_at !== null,
  )
  return cancel?.completed_at ?? null
}
