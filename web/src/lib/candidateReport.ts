// The evaluation of one candidate for one posting as a file a person saves
// from the card, to show how a score came about when it is asked or
// disputed. A fixed template over the card and the record: no model writes
// it and nothing leaves the browser. It names the candidate by pseudonym
// only. Quotes and typed names stand in indented blocks or are stripped of
// markup, so nothing of a CV is read as formatting.
import type { Card, EvaluationRecord, Posting } from '../api/client'
import type { Lang } from '../i18n/lang'
import type { TextKey } from '../locales'
import { actorName } from './actor'
import { shownNotes } from './note'
import type { Words } from './signalRows'
import { shownStatus } from './status'
import { visible } from './visible'

// One line of text that came from a posting, a CV or a person.
const plain = (text: string) =>
  visible(text)
    .replace(/\s+/g, ' ')
    // The backslash is in the class too: one in the text would else undo
    // the escape of the sign after it.
    .replace(/[\\<>`*_[\]|#]/g, '\\$&')

const block = (text: string) =>
  visible(text)
    .split(/\r\n|\r|\n/)
    .map((line) => `    ${line}`)

export function candidateReport(
  card: Card,
  posting: Posting,
  record: EvaluationRecord,
  words: Words & { lang: Lang },
  // The card was opened from the list cut to the people who applied, so the
  // rank on it is the place among them.
  { applicantsOnly = false, now = new Date() }: { applicantsOnly?: boolean; now?: Date } = {},
): string {
  const { t, number, lang } = words
  const time = new Intl.DateTimeFormat(lang, { dateStyle: 'long', timeStyle: 'short', hourCycle: 'h23' })
  const when = (iso: string) => time.format(new Date(iso))
  const status = (value: string) => t(`candidate.status.${value}` as TextKey)

  const lines = [
    `# ${t('candidate.record.title')}`,
    '',
    `- ${t('candidate.record.candidate')}: ${card.pseudonym}`,
    `- ${t('candidate.record.posting')}: ${plain(card.title ?? '')} (${card.posting_id})`,
    `- ${t('candidate.record.made')}: ${time.format(now)}`,
    `- ${t('candidate.record.judge')}: ${record.judge}`,
    '',
    `## ${t('candidate.score.title')}`,
    '',
    `- ${t('candidate.score.total')}: ${number(card.score, 2)}`,
    `- ${t('candidate.score.coverage')}: ${number(card.coverage, 2)}`,
    `- ${t('candidate.score.similarity')}: ${number(card.similarity, 2)} (${t('candidate.record.share', {
      share: number(Math.round(posting.weights.similarity * 100)),
    })})`,
    `- ${t('candidate.rank', { rank: number(card.rank), total: number(card.pool_size) })}${
      applicantsOnly ? ` (${t('candidate.record.applicants')})` : ''
    }`,
  ]
  if (card.dates_apart) lines.push(`- ${t('candidate.apart.chip')}`)

  lines.push('', `## ${t('candidate.record.requirements')}`)
  for (const item of card.items) {
    const asked = posting.requirements.find((r) => r.skill === item.skill)
    const shown = shownStatus(item)
    lines.push(
      '',
      `### ${plain(item.skill)}`,
      '',
      `- ${t(`candidate.record.importance.${item.importance}` as TextKey)}`,
    )
    if (asked?.min_years) {
      lines.push(`- ${t('candidate.record.years', { years: number(asked.min_years) })}`)
    }
    if (item.group) lines.push(`- ${t('candidate.record.alternative')}`)
    lines.push(`- ${t('candidate.record.status')}: **${status(shown)}**`)
    for (const note of shownNotes(item.note)) {
      lines.push(`- ${'raw' in note ? plain(note.raw) : t(note.key, note.values)}`)
    }
    if (item.list_only) lines.push(`- ${t('candidate.listOnly.note')}`)
    if (shown !== 'unknown' && item.quote.trim() !== '') {
      lines.push('', `${t('candidate.record.quote')}:`, '', ...block(item.quote))
    }
  }

  const steps = [
    ...record.checks.map(
      (c) =>
        `- ${when(c.decided_at)}: ${t('candidate.record.check', {
          name: plain(actorName(t, c.decided_by)),
          skill: plain(c.skill),
          choice: status(c.choice),
        })}`,
    ),
    ...record.requests.flatMap((r) => {
      const action = t(`candidate.record.action.${r.action}` as TextKey)
      const found = [
        `- ${when(r.requested_at)}: ${t('candidate.record.asked', { name: plain(actorName(t, r.requested_by)), action, id: String(r.id) })}`,
      ]
      if (r.decided_by && r.decided_at) {
        const key = r.status === 'rejected' ? 'candidate.record.rejected' : 'candidate.record.approved'
        found.push(`- ${when(r.decided_at)}: ${t(key, { name: plain(actorName(t, r.decided_by)), id: String(r.id) })}`)
      }
      if (r.completed_at) found.push(`- ${when(r.completed_at)}: ${t('candidate.record.sent', { id: String(r.id) })}`)
      return found
    }),
  ]
  if (card.reserve) {
    steps.push(
      `- ${t('candidate.reserve.by', { name: plain(actorName(t, card.reserve.reserved_by)), when: when(card.reserve.reserved_at) })}`,
    )
  }
  lines.push(
    '',
    `## ${t('candidate.record.people')}`,
    '',
    ...(steps.length > 0 ? steps : [t('candidate.record.nobody')]),
    '',
    `## ${t('candidate.record.limits')}`,
    '',
    `- ${t('candidate.record.limit.suggestion')}`,
    `- ${t('candidate.record.limit.quotes')}`,
    `- ${t('candidate.record.limit.unknown')}`,
    `- ${t('candidate.record.limit.law')}`,
    '',
  )
  return lines.join('\n')
}
