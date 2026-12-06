import type { ReactNode } from 'react'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { visible } from '../lib/visible'

// The text of a CV as a person reads it. The server puts a mark where it
// took an identity value out ([NAME], [EMAIL], ...), and those marks showed
// on the screen as codes, in English on a Turkish screen too. Here each one
// is a small chip that says in the screen's language what was hidden ("ad
// gizli"). Only the screen changes: the text the model and the scoring read
// keeps the marks, and a quote is found in the text as before, as the chip
// is drawn inside the stretch the mark stood in. The rest of the text goes
// through `visible`, so a character a person cannot see is still shown.

// The marks of src/identity/detect.py and tagger.py; each has its text
// under common.idMark.
const MARK = /\[(NAME|EMAIL|PHONE|LINK|ADDRESS|BIRTH|ID|PERSON)\]/g

export function CvText({ text }: { text: string }) {
  const { t } = useI18n()
  const pieces: ReactNode[] = []
  let from = 0
  for (const match of text.matchAll(MARK)) {
    const at = match.index ?? 0
    if (at > from) pieces.push(visible(text.slice(from, at)))
    pieces.push(
      <span key={at} className="id-mark" data-tip={t('common.idMark.tip')}>
        {t(`common.idMark.${match[1]}` as TextKey)}
      </span>,
    )
    from = at + match[0].length
  }
  if (from < text.length) pieces.push(visible(text.slice(from)))
  return <>{pieces}</>
}
