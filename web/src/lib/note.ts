import type { TextKey } from '../locales'

// A judgement's note says what the program did to the model's answer, or
// warns the reader. The API gives it as English sentences joined with "; ".
// The sentences known here are shown in the language of the screen; any
// other is shown as it came, so a new note is never hidden by this table.
// Until 2026-11-30 the card showed no note at all, and a requirement met by
// years stated apart from the thing looked like any other.
export type ShownNote = (
  | { key: TextKey; values?: Record<string, string> }
  | { raw: string }
) & { warning?: boolean }

const KNOWN: [RegExp, TextKey, string[]?][] = [
  [/^the years are stated apart from the thing: ([\d.]+) of (\d+) years are shown with it$/, 'candidate.note.apart', ['have', 'asked']],
  [/^(?:met: )?the CV shows ([\d.]+) years of (\d+)$/, 'candidate.note.short', ['have', 'asked']],
  [/^the quote was replaced with the line the years come from$/, 'candidate.note.yearsLine'],
  [/^the quote was limited to one of its pieces$/, 'candidate.note.limited'],
  [/^(?:met|partial|not_met): quote not in CV$/, 'candidate.note.notInCv'],
  [/^(?:met|partial|not_met) without a quote$/, 'candidate.note.noQuote'],
  [/^(?:met|partial|not_met): the quote does not (?:mention|show) the requirement$/, 'candidate.note.notShown'],
  [/^(?:met|partial|not_met): the second look could not be read$/, 'candidate.note.unreadable'],
  [/^answer not valid$/, 'candidate.note.unreadable'],
  [/^(?:met|partial): the CV shows no years$/, 'candidate.note.noYears'],
  [/^(?:met|partial): no line shows the years counted$/, 'candidate.note.noYearsLine'],
  [/^met: named only in a list of skills$/, 'candidate.note.listOnly'],
  [/^the CV is too long for the model's window and was not read$/, 'candidate.note.tooLong'],
]

export function shownNotes(note: string): ShownNote[] {
  return note
    .split('; ')
    .map((part) => part.trim())
    .filter((part) => part !== '')
    .map((part) => {
      for (const [pattern, key, names] of KNOWN) {
        const found = pattern.exec(part)
        if (!found) continue
        const values = names && Object.fromEntries(names.map((name, i) => [name, found[i + 1]]))
        return { key, values, warning: key === 'candidate.note.apart' }
      }
      return { raw: part }
    })
}
