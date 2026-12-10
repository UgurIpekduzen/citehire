// Find the quotes of the judgements in the text of a CV, to mark them.
//
// The quotes were checked against the CV by the server with spacing and
// case ignored (and curly quotes read as plain ones), so they are looked
// for the same way here: words kept, any run of white space matching any
// other, case ignored.

export interface Segment {
  text: string
  // The quotes (their numbers) this stretch of the CV belongs to; empty
  // for text no quote touches.
  marked: readonly number[]
  // The stretch states a protected category the judge did not read.
  left: boolean
}

const QUOTE_MARKS: Record<string, string> = {
  "'": "['’‘]",
  '’': "['’‘]",
  '‘': "['’‘]",
  '"': '["“”]',
  '“': '["“”]',
  '”': '["“”]',
}

function escapeRegex(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function patternOf(quote: string): RegExp | null {
  const words = quote.trim().split(/\s+/).filter(Boolean)
  if (words.length === 0) return null
  const source = words
    .map((word) =>
      Array.from(word, (char) => QUOTE_MARKS[char] ?? escapeRegex(char)).join(''),
    )
    .join('\\s+')
  return new RegExp(source, 'i')
}

// The stretch of the CV a quote stands for, or null if it is not found.
export function locate(content: string, quote: string): [number, number] | null {
  const pattern = patternOf(quote)
  const found = pattern?.exec(content)
  return found ? [found.index, found.index + found[0].length] : null
}

// A quote as the CV writes it: the found stretch keeps the CV's own line
// breaks, where the quote came back as one line. A quote that is not found
// is given as it came.
export function asInCv(content: string, quote: string): string {
  const span = locate(content, quote)
  return span ? content.slice(span[0], span[1]) : quote
}

// Cut the CV into stretches, each with the quotes that cover it. Quotes
// that overlap share their stretch; quotes that are not found mark nothing.
export function segments(
  content: string,
  quotes: readonly string[],
  leftOut: readonly (readonly [number, number])[] = [],
): Segment[] {
  const spans = quotes.flatMap((quote, number) => {
    const span = locate(content, quote)
    return span ? [{ span, number }] : []
  })
  const cuts = [
    ...new Set([0, content.length, ...spans.flatMap(({ span }) => span), ...leftOut.flat()]),
  ]
    .filter((at) => at >= 0 && at <= content.length)
    .sort((a, b) => a - b)
  const out: Segment[] = []
  for (let i = 0; i + 1 < cuts.length; i += 1) {
    const [from, to] = [cuts[i], cuts[i + 1]]
    if (from === to) continue
    const marked = spans
      .filter(({ span }) => span[0] <= from && to <= span[1])
      .map(({ number }) => number)
    const left = leftOut.some(([start, end]) => start <= from && to <= end)
    out.push({ text: content.slice(from, to), marked, left })
  }
  return out
}
