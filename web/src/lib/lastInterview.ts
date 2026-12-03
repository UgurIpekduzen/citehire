// What the candidate card says about the interviews of one candidate: an
// invitation that waits for a decision, else the latest invitation sent and
// what became of it, else nothing. Pure: it reads the lists the API gave
// and shows no identity value.
import type { Approval, Interview } from '../api/client'

export type InterviewLine =
  | { kind: 'none' }
  | { kind: 'waiting'; request: Approval; earlier: number }
  | {
      kind: 'interview'
      interview: Interview
      // 'change': a reschedule or a cancel of it waits.
      state: 'scheduled' | 'cancelled' | 'change'
      // The request the queue opens on: the change that waits, else the
      // invitation itself.
      request: number
      earlier: number
    }

/** The line of a candidate's interviews. A waiting invitation comes first:
 *  it is what a person still has to act on. */
export function lastInterview(
  interviews: readonly Interview[],
  approvals: readonly Approval[],
  pseudonym: string,
): InterviewLine {
  const sent = interviews
    .filter((i) => i.pseudonym === pseudonym)
    .sort((a, b) => Date.parse(b.sent_at) - Date.parse(a.sent_at))
  const waiting = approvals
    .filter(
      (a) =>
        a.pseudonym === pseudonym && a.action === 'invitation' && !a.sent && a.status !== 'rejected',
    )
    .sort((a, b) => b.id - a.id)[0]
  if (waiting !== undefined) return { kind: 'waiting', request: waiting, earlier: sent.length }
  const latest = sent[0]
  if (latest === undefined) return { kind: 'none' }
  return {
    kind: 'interview',
    interview: latest,
    state: latest.open_change !== null ? 'change' : latest.state,
    request: latest.open_change?.id ?? latest.id,
    earlier: sent.length - 1,
  }
}
