// Writes the characters a person cannot see as visible marks. Text that comes
// from a CV, from a model or from a typed field is shown as it is, and some
// characters in it change what a reader sees without being seen: a reversing
// mark (U+202E) turns the words after it around, a zero-width character hides
// a break inside a word, and the tag characters (U+E0000 to U+E007F) carry a
// whole sentence that is not shown. Each one is shown as ⟦U+XXXX⟧, so what
// the screen says is what the text holds. A joiner (U+200C, U+200D) stays:
// scripts and emoji use it.
//
// Line breaks and tabs stay as they are; every other control character, the
// marks that set the direction of text, the invisible operators and the byte
// order mark are marked.
// Matching control characters is the point of this pattern. Every one is
// written as an escape: typed as itself it could not be seen in the source.
const HIDDEN =
  // eslint-disable-next-line no-control-regex
  /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F-\u009F\u061C\u200B\u200E\u200F\u202A-\u202E\u2060-\u2064\u2066-\u206F\uFEFF\uFFF9-\uFFFB]|[\u{E0000}-\u{E007F}]/gu

export function visible(text: string): string {
  return text.replace(HIDDEN, (mark) => {
    const code = mark.codePointAt(0) ?? 0
    return `⟦U+${code.toString(16).toUpperCase().padStart(4, '0')}⟧`
  })
}
