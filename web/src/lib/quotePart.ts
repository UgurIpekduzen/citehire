// The first CV line of a quote, for a list line with room for one claim.
//
// The model's quote can run over several bullet lines of a CV, which come
// back joined by a dash (" - Works with ..."). A list line shows the first
// of them and an ellipsis, and the whole quote stays in its tip and on the
// candidate card. A dash between figures ("2019 - 2021") is no bullet: only
// a dash before a capital letter or a line break cuts.
const BULLET = /\s*\n\s*|\s+[-•–]\s+(?=\p{Lu})/u

export function quotePart(quote: string): string {
  const text = quote.trim().replace(/^[-•–]\s+/, '')
  const first = text.split(BULLET)[0].trim()
  return first.length < text.length ? `${first} …` : first
}
