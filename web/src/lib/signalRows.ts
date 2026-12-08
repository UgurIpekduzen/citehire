// The rows of the "Real use" counts: one list for the table of the System
// page and for the downloaded report, so the two can not drift apart.
import type { ReaderSignals } from '../api/client'
import type { TextKey } from '../locales'

export interface Words {
  t: (key: TextKey, params?: Record<string, string | number>) => string
  number: (value: number, digits?: number) => string
}

type Correction = 'removed' | 'added' | 'importance_changed' | 'years_changed' | 'ungrouped'

export function signalGroups({ t, number }: Words) {
  const average = (sum: number, count: number) => (count === 0 ? '–' : number(sum / count, 1))
  const share = (part: number, whole: number) =>
    whole === 0 ? '–' : t('status.quality.pct', { value: number((part / whole) * 100, 0) })
  const of = (part: number, whole: number) => t('status.signals.of', { part: number(part), whole: number(whole) })
  // The counts of corrections mean nothing before a list was confirmed.
  const corrected = (key: Correction) => ({
    key,
    value: (r: ReaderSignals) => average(r[key], r.reviewed),
  })

  return [
    {
      title: 'reading',
      rows: [
        { key: 'postings', value: (r: ReaderSignals) => number(r.postings) },
        { key: 'items', value: (r: ReaderSignals) => average(r.items, r.postings) },
        { key: 'empty', value: (r: ReaderSignals) => of(r.empty, r.postings) },
        { key: 'no_preferred', value: (r: ReaderSignals) => of(r.no_preferred, r.postings) },
        { key: 'long_names', value: (r: ReaderSignals) => share(r.long_names, r.items) },
        { key: 'groups', value: (r: ReaderSignals) => average(r.groups, r.postings) },
        { key: 'dropped', value: (r: ReaderSignals) => average(r.dropped, r.postings) },
        { key: 'excluded', value: (r: ReaderSignals) => average(r.excluded, r.postings) },
      ],
    },
    {
      title: 'review',
      rows: [
        { key: 'reviewed', value: (r: ReaderSignals) => of(r.reviewed, r.postings) },
        { key: 'untouched', value: (r: ReaderSignals) => of(r.untouched, r.reviewed) },
        corrected('removed'),
        corrected('added'),
        corrected('importance_changed'),
        corrected('years_changed'),
        corrected('ungrouped'),
      ],
    },
  ]
}
