// What the numbers of the ranking and fairness measures say, one place for
// the panel of the System page and for the downloaded report.
import type { Check, CheckRun } from '../api/client'
import type { Words } from './signalRows'

export interface Line {
  label: string
  value: string
}

// The counts of the fairness test that must all be 0: the test allows no
// change (its tolerances were written before the first run).
const MUST_BE_ZERO = ['status_changed', 'score_changed', 'rank_changed', 'reply_changed', 'postings_changed']

export const fairnessHolds = (run: CheckRun) => MUST_BE_ZERO.every((key) => run.numbers[key] === 0)

export function checkLines(check: Check, run: CheckRun, { t, number }: Words): Line[] {
  const n = run.numbers
  const of = (part: number, whole: number) => t('status.signals.of', { part: number(part), whole: number(whole) })
  if (check.name === 'match') {
    return [
      { label: t('status.checks.ndcg'), value: number(n.ndcg, 3) },
      { label: t('status.checks.precision'), value: number(n.precision, 3) },
      { label: t('status.checks.words'), value: number(n.bm25, 3) },
    ]
  }
  return [
    { label: t('status.checks.statusChanged'), value: of(n.status_changed, n.pairs) },
    { label: t('status.checks.scoreChanged'), value: of(n.score_changed, n.pairs) },
    { label: t('status.checks.rankChanged'), value: of(n.rank_changed, n.pairs) },
    { label: t('status.checks.replyChanged'), value: of(n.reply_changed, n.pairs) },
    { label: t('status.checks.postingsChanged'), value: of(n.postings_changed, n.postings) },
    { label: t('status.checks.controlsChanged'), value: of(n.controls_changed, n.controls) },
  ]
}

// What moved since the run before, in one sentence.
export function checkChange(check: Check, noise: number, { t, number }: Words): string {
  const [before, last] = [check.runs[check.runs.length - 2], check.runs[check.runs.length - 1]]
  if (before === undefined) return t('status.quality.first')
  if (check.name === 'match') {
    if (Math.abs(last.numbers.ndcg - before.numbers.ndcg) < noise) return t('status.quality.same')
    return t('status.checks.moved', { before: number(before.numbers.ndcg, 3), after: number(last.numbers.ndcg, 3) })
  }
  return Object.keys(last.numbers).every((key) => last.numbers[key] === before.numbers[key])
    ? t('status.checks.unchanged')
    : t('status.checks.changed')
}
