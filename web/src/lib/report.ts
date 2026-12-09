// The extraction report a person downloads from the System page, in the
// language of the interface. A fixed template filled with the numbers of
// the measure history and of the real-use counts: no model writes it and
// nothing leaves the browser. It names no posting, company or skill, so the
// moves of single groups (a group of the real set carries a company's name)
// are only counted.
import type { MeasureSet, Measures, ReadingSignals } from '../api/client'
import type { Lang } from '../i18n/lang'
import { dictionaries, type TextKey } from '../locales'
import { checkChange, checkLines, fairnessHolds } from './checks'
import { signalGroups, type Words } from './signalRows'

export function setName(t: Words['t'], name: string): string {
  const key = `status.quality.set.${name}`
  // The name comes from the measure history, so a set the page has no name
  // for (a new one) is data and not a missing text: it shows the name it
  // has. The dictionary is asked first because `t` throws on a missing key
  // while developing, which broke the whole System page.
  return key in dictionaries.en ? t(key as TextKey) : name
}

const row = (cells: string[]) => `| ${cells.join(' | ')} |`

function table(head: string[], rows: string[][]): string[] {
  return [row(head), row(head.map(() => '---')), ...rows.map(row)]
}

export function extractionReport(
  measures: Measures,
  signals: ReadingSignals,
  words: Words & { lang: Lang },
  now: Date = new Date(),
): string {
  const { t, number, lang } = words
  const percent = (value: number) => t('status.quality.pct', { value: number(value * 100, 1) })
  const day = new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'long', year: 'numeric' })

  function change(set: MeasureSet): string {
    if (set.runs.length < 2) return t('status.report.first')
    if (set.moved.length === 0) return t('status.report.same')
    const parts = set.moved
      .filter((move) => move.group === 'all')
      .map(
        (move) =>
          `${t(`status.quality.${move.metric}` as TextKey).toLowerCase()} ${percent(move.before)} → ${percent(move.after)}`,
      )
    const groups = new Set(set.moved.filter((move) => move.group !== 'all').map((move) => move.group))
    if (groups.size > 0) parts.push(t('status.report.groups', { count: number(groups.size) }))
    return parts.join(', ')
  }

  const measured = measures.sets.map((set) => {
    const last = set.runs[set.runs.length - 1]
    const name = setName(t, set.name)
    if (last === undefined) return [name, '–', '–', '–', '–', '–', '–', '–', t('status.report.none'), '–']
    return [
      name,
      number(last.postings),
      number(last.repeat),
      day.format(new Date(last.when)),
      percent(last.precision),
      percent(last.recall),
      percent(last.importance),
      percent(last.years),
      change(set),
      last.commit,
    ]
  })

  const lines = [
    `# ${t('status.report.title')}`,
    '',
    t('status.report.made', { when: day.format(now) }),
    '',
    `## ${t('status.report.sets')}`,
    '',
    ...table(
      [
        t('status.report.set'),
        t('status.report.postings'),
        t('status.report.repeats'),
        t('status.report.measured'),
        t('status.quality.precision'),
        t('status.quality.recall'),
        t('status.quality.importance'),
        t('status.quality.years'),
        t('status.report.change'),
        t('status.report.commit'),
      ],
      measured,
    ),
    '',
    t('status.quality.legend'),
    '',
    `## ${t('status.checks.title')}`,
    '',
    ...measures.checks.flatMap((check) => {
      const last = check.runs[check.runs.length - 1]
      const head = [`### ${t(`status.checks.name.${check.name}` as TextKey)}`, '']
      if (last === undefined) return [...head, t('status.checks.none'), '']
      return [
        ...head,
        t('status.checks.last', { when: day.format(new Date(last.when)) }),
        '',
        ...(check.name === 'fairness'
          ? [t(fairnessHolds(last) ? 'status.checks.holds' : 'status.checks.broken'), '']
          : []),
        ...checkLines(check, last, words).map((line) => `- ${line.label}: ${line.value}`),
        `- ${checkChange(check, measures.noise, words)}`,
        '',
      ]
    }),
    `## ${t('status.signals.title')}`,
    '',
  ]

  if (signals.postings === 0) {
    lines.push(t('status.signals.none'))
  } else {
    const readers = signals.readers
    const rows = signalGroups(words).flatMap((group) => [
      [`**${t(`status.signals.${group.title}` as TextKey)}**`, ...readers.map(() => '')],
      ...group.rows.map((item) => [
        t(`status.signals.row.${item.key}` as TextKey),
        ...readers.map((reader) => item.value(reader)),
      ]),
    ])
    lines.push(
      t('status.signals.window', { count: number(signals.postings) }),
      '',
      ...table(['', ...readers.map((r) => t(`status.signals.by.${r.read_by}` as TextKey))], rows),
    )
    const skipped = Object.entries(signals.skipped)
    if (skipped.length > 0) {
      lines.push(
        '',
        t('status.signals.skipped'),
        '',
        ...skipped.map(([reason, count]) => `- ${t(`status.signals.why.${reason}` as TextKey)}: ${number(count)}`),
      )
    }
  }

  lines.push(
    '',
    `## ${t('status.report.limits')}`,
    '',
    `- ${t('status.report.limit.lists')}`,
    `- ${t('status.report.limit.local')}`,
    `- ${t('status.report.limit.counts')}`,
    `- ${t('status.report.limit.checks')}`,
    '',
  )
  return lines.join('\n')
}

// Hand a text to the browser as a file to save.
export function saveFile(name: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}
