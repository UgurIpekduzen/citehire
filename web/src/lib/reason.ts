import type { TextKey } from '../locales'

// The API gives the reason an answer was withheld as an English sentence
// (the critic's outcome or the question step's note). The words known here
// are shown in the language of the screen; "kept" means nothing was
// withheld, so there is no reason to show. Any other text is shown as it
// came, so a new reason is never hidden by this table.
const KNOWN: Record<string, TextKey | null> = {
  kept: null,
  'critic unavailable': 'candidate.reason.criticUnavailable',
  'quote not found in a CV that was read': 'candidate.reason.quoteMissing',
  'quote does not settle it': 'candidate.reason.quoteWeak',
  "the quote is not in this candidate's CV": 'candidate.reason.quoteMissing',
  'the reply could not be read': 'candidate.reason.unreadable',
}

export type ShownReason = { key: TextKey } | { raw: string } | null

export function shownReason(reason: string | null): ShownReason {
  if (reason === null || reason.trim() === '') return null
  if (reason in KNOWN) {
    const key = KNOWN[reason]
    return key === null ? null : { key }
  }
  return { raw: reason }
}
