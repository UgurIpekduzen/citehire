import type { Judgement } from '../api/client'

// A claim (anything but "unknown") is shown only with its quote. The API
// already turns a claim without one into "unknown"; this is the same rule
// at the screen, so nothing unquoted is ever shown as a finding.
export function shownStatus(item: Judgement): Judgement['status'] {
  return item.status !== 'unknown' && item.quote.trim() === '' ? 'unknown' : item.status
}
