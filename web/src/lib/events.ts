// The latest events of the approval screen: asked, decided and sent, newest
// first. A record never holds a step's time before the one it follows, but
// when the server's clock steps back two steps can hold the same time; the
// order of the steps, then the number of the request, decide then.
import type { Approval } from '../api/client'

export interface ApprovalEvent {
  at: string
  kind: 'requested' | 'approved' | 'rejected' | 'sent'
  a: Approval
}

const STEP: Record<ApprovalEvent['kind'], number> = {
  requested: 0,
  approved: 1,
  rejected: 1,
  sent: 2,
}

export function latestEvents(approvals: Approval[], limit = 12): ApprovalEvent[] {
  return approvals
    .flatMap((a): ApprovalEvent[] => [
      { at: a.requested_at, kind: 'requested', a },
      ...(a.decided_at
        ? [
            {
              at: a.decided_at,
              kind: a.status === 'rejected' ? ('rejected' as const) : ('approved' as const),
              a,
            },
          ]
        : []),
      ...(a.completed_at ? [{ at: a.completed_at, kind: 'sent' as const, a }] : []),
    ])
    .sort(
      (x, y) =>
        Date.parse(y.at) - Date.parse(x.at) || y.a.id - x.a.id || STEP[y.kind] - STEP[x.kind],
    )
    .slice(0, limit)
}
