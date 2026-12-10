import type { Reserve } from '../api/client'
import type { TextKey } from '../locales'
import { actorName } from './actor'

type Translate = (key: TextKey, params?: Readonly<Record<string, string | number>>) => string

// Who set a candidate aside, when, and the note, as one line for the tip of
// the reserve chip.
export function reserveTip(t: Translate, lang: string, reserve: Reserve): string {
  const stamp = new Intl.DateTimeFormat(lang, {
    dateStyle: 'medium',
    timeStyle: 'short',
    hourCycle: 'h23',
  })
  const by = t('candidate.reserve.by', {
    name: actorName(t, reserve.reserved_by),
    when: stamp.format(new Date(reserve.reserved_at)),
  })
  if (reserve.note === '') return by
  const noted = t('candidate.reserve.noted', { note: reserve.note })
  return `${by}. ${noted}`
}
