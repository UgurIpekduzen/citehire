import type { TextKey } from '../locales'

// The API gives its refusals as English sentences in `detail`. The ones
// known here are shown in the language of the screen; any other text is
// shown as it came, so a new error is never hidden by this table (the
// same plan as lib/reason.ts). A sentence with a value in it (a skill, a
// request number) is matched by a pattern and the value is put into the
// translated text.
const EXACT: Record<string, TextKey> = {
  'no posting with this id': 'common.detail.noPosting',
  'no CV with this pseudonym': 'common.detail.noCv',
  'no candidate has this pseudonym': 'common.detail.noCandidate',
  'the candidate has no usable e-mail address': 'common.detail.noAddress',
  'a requirement needs a name': 'common.detail.needsName',
  'starts_at needs a timezone': 'common.detail.noStart',
  'starts_at is in the past': 'common.detail.startPast',
}

type Pattern = [RegExp, TextKey, string[]]

// Each pattern lists the names of its captured values, in order.
const PATTERNS: Pattern[] = [
  [/^'(.*)' is listed twice$/s, 'common.detail.listedTwice', ['skill']],
  [
    /^'(.*)' touches a protected attribute \((.*)\) and cannot be a requirement$/s,
    'common.detail.protected',
    ['skill', 'categories'],
  ],
  [/^minutes must be from (\d+) to (\d+)$/, 'common.detail.minutes', ['from', 'to']],
  [/^\w+ is longer than (\d+)(?: characters)?$/, 'common.detail.tooLong', ['max']],
  [/^\w+ looks like it holds identity \((.*)\)$/, 'common.detail.holdsIdentity', ['kinds']],
  [/^no request (\d+)$/, 'common.detail.noProposal', ['id']],
  [/^request (\d+) was already decided$/, 'common.detail.decided', ['id']],
  [/^request (\d+) was already used$/, 'common.detail.used', ['id']],
  [/^request (\d+) is (\w+)$/, 'common.detail.notReady', ['id', 'state']],
  [/^the e-mail could not be sent: (.*)$/, 'common.detail.notSent', ['cause']],
]

// The states a request can be in, as the approval screen words them.
const STATES: Record<string, TextKey> = {
  pending: 'approvals.state.pending',
  approved: 'approvals.state.approved',
  sent: 'approvals.state.sent',
  rejected: 'approvals.state.rejected',
}

export type Translate = (key: TextKey, params?: Readonly<Record<string, string | number>>) => string

// Return the detail in the language of the screen, or as it came when it
// is not a known one.
export function shownDetail(detail: string, t: Translate): string {
  const exact = EXACT[detail]
  if (exact !== undefined) return t(exact)
  for (const [pattern, key, names] of PATTERNS) {
    const match = pattern.exec(detail)
    if (match === null) continue
    const values: Record<string, string> = {}
    names.forEach((name, index) => {
      values[name] = match[index + 1]
    })
    if (key === 'common.detail.notReady') {
      const state = STATES[values.state]
      if (state === undefined) return detail
      values.state = t(state)
    }
    return t(key, values)
  }
  return detail
}
