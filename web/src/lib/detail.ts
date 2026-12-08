import type { TextKey } from '../locales'

// The API gives its refusals as English sentences in `detail`. The ones
// known here are shown in the language of the screen; any other text is
// shown as it came, so a new error is never hidden by this table (the
// same plan as lib/reason.ts). A sentence with a value in it (a skill, a
// request number) is matched by a pattern and the value is put into the
// translated text.
const EXACT: Record<string, TextKey> = {
  'no posting with this id': 'common.detail.noPosting',
  'the requirements changed while the pool was judged': 'common.detail.listChanged',
  'this requirement waits for no check': 'common.detail.noCheckWaits',
  'no CV with this pseudonym': 'common.detail.noCv',
  'no candidate has this pseudonym': 'common.detail.noCandidate',
  'the candidate has no usable e-mail address': 'common.detail.noAddress',
  'a requirement needs a name': 'common.detail.needsName',
  'starts_at needs a timezone': 'common.detail.noStart',
  'starts_at is in the past': 'common.detail.startPast',
  'nothing would change': 'common.detail.nothingChanges',
  'the working day must end after it starts': 'common.detail.dayOrder',
  'the lunch break must be inside the working day': 'common.detail.lunchInside',
  'the time zone is not known': 'common.detail.badZone',
  'an official holiday cannot be changed': 'common.detail.officialLocked',
  'the meeting falls on a day off': 'common.detail.dayOff',
  'no special day on this date': 'common.detail.noSpecialDay',
  'a special day needs a name': 'common.detail.dayNeedsName',
  'a short day needs an end time': 'common.detail.shortNeedsEnd',
  'a holiday has no end time': 'common.detail.holidayNoEnd',
  'a special day is a holiday or a short day': 'common.detail.dayKind',
  'at least one working day is needed': 'common.detail.noWorkDay',
  'the PDF cannot be opened: it is broken or needs a password': 'common.detail.pdfBroken',
  'the PDF has no pages': 'common.detail.pdfNoPages',
  'the image cannot be decoded': 'common.detail.imageBroken',
  'the file is empty': 'common.detail.fileEmpty',
  'the file is not a PDF, PNG or JPEG': 'common.detail.fileType',
  'no text was found in the file': 'common.detail.fileNoText',
}

type Pattern = [RegExp, TextKey, string[]]

// Each pattern lists the names of its captured values, in order.
const PATTERNS: Pattern[] = [
  [
    /^years wait for a person's check on the candidate card: (.*)$/s,
    'common.detail.yearsWait',
    ['list'],
  ],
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
  [/^no interview (\d+)$/, 'common.detail.noInterview', ['id']],
  [/^interview (\d+) is cancelled$/, 'common.detail.interviewCancelled', ['id']],
  [/^interview (\d+) already has a change waiting$/, 'common.detail.changeWaiting', ['id']],
  [/^interview (\d+) has already started$/, 'common.detail.interviewStarted', ['id']],
  [/^request (\d+) was already decided$/, 'common.detail.decided', ['id']],
  [/^request (\d+) was already used$/, 'common.detail.used', ['id']],
  [/^request (\d+) is (\w+)$/, 'common.detail.notReady', ['id', 'state']],
  [/^the meeting must be within working hours \((.+)\)$/, 'common.detail.outsideHours', ['hours']],
  [/^the meeting falls on a holiday \((.+)\)$/, 'common.detail.onHoliday', ['name']],
  [/^the meeting must end by (\d\d:\d\d) on a short day \((.+)\)$/, 'common.detail.shortDayEnd', ['time', 'name']],
  [/^the meeting overlaps another interview \((.+)\)$/, 'common.detail.overlaps', ['who']],
  [/^the meeting overlaps the lunch break \((.+)\)$/, 'common.detail.lunchBreak', ['hours']],
  [/^the e-mail could not be sent: (.*)$/, 'common.detail.notSent', ['cause']],
  [/^the PDF has (\d+) pages; at most (\d+) are read$/, 'common.detail.pdfPages', ['count', 'max']],
  [/^the file is (?:bigger than|over) (\d+) bytes$/, 'common.detail.fileBig', ['max']],
  [/^send the file as one of .*$/, 'common.detail.fileType', []],
  [/^the OCR model did not give a usable answer: (.*)$/, 'common.detail.ocrDown', ['cause']],
  [/^the identity tagger is on but does not answer: .*$/, 'common.detail.taggerDown', []],
  [/^the identity tagger is on but has no token: .*$/, 'common.detail.taggerNoToken', []],
  [/^the identity tagger gave an unreadable answer$/, 'common.detail.taggerBad', []],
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
