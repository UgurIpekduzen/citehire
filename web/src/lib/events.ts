// The latest events of the approval screen: asked, decided and sent, newest
// first. A record never holds a step's time before the one it follows, but
// when the server's clock steps back two steps can hold the same time; the
// order of the steps, then the number of the request, decide then.
import type { Approval } from '../api/client'
import type { I18n } from '../i18n/context'
import { actorName } from './actor'
import type { TextKey } from '../locales'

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

// The line of an event, as the steps of an interview
// write it: a change to a sent invitation (a reschedule or a cancel) names
// its kind; the decisions read the same.
function eventKey(action: string, kind: ApprovalEvent['kind']): TextKey {
  if (action !== 'invitation') {
    if (kind === 'requested') return 'approvals.audit.requestedChange'
    if (kind === 'sent') return 'approvals.audit.sentChange'
  }
  return `approvals.audit.${kind}` as TextKey
}

export function eventText(t: I18n['t'], event: ApprovalEvent): string {
  return t(eventKey(event.a.action, event.kind), {
    pseudonym: event.a.pseudonym,
    who: actorName(t, event.a.decided_by ?? ''),
    kind: t(
      event.a.action === 'cancel' ? 'approvals.audit.kind.cancel' : 'approvals.audit.kind.reschedule',
    ),
  })
}
