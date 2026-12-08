// How the postings people upload are read, on the System page under the
// measures: for each reader what the latest postings gave and what a person
// had to correct before confirming. The measures compare with a list written
// in advance, these numbers need none, so a new kind of posting that is read
// badly shows here first. Numbers only (`GET /reading-signals`).
import { useEffect, useState } from 'react'
import { ApiError, type Api, type ReaderSignals, type ReadingSignals as Signals } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'

export function ReadingSignals({ api }: { api: Api }) {
  const { t, number } = useI18n()
  const { hasToken, forget } = useAuth()
  const [signals, setSignals] = useState<Signals | null>(null)

  useEffect(() => {
    if (!hasToken) return
    api
      .readSignals()
      .then(setSignals)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) forget()
        setSignals(null)
      })
  }, [api, hasToken, forget])

  if (!hasToken || signals === null) return null

  const average = (sum: number, count: number) => (count === 0 ? '–' : number(sum / count, 1))
  const share = (part: number, whole: number) =>
    whole === 0 ? '–' : t('status.quality.pct', { value: number((part / whole) * 100, 0) })
  const of = (part: number, whole: number) => t('status.signals.of', { part: number(part), whole: number(whole) })
  // The counts of corrections mean nothing before a list was confirmed.
  const corrected = (key: 'removed' | 'added' | 'importance_changed' | 'years_changed' | 'ungrouped') => ({
    key,
    value: (r: ReaderSignals) => average(r[key], r.reviewed),
  })

  const groups = [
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
  const skipped = Object.entries(signals.skipped)

  return (
    <section className="card stack" aria-labelledby="signals-title">
      <h2 id="signals-title" className="h2">
        {t('status.signals.title')}
      </h2>
      <p className="muted small">{t('status.signals.text')}</p>
      {signals.postings === 0 ? (
        <p className="small muted">{t('status.signals.none')}</p>
      ) : (
        <>
          <p className="small muted">{t('status.signals.window', { count: number(signals.postings) })}</p>
          <table className="signals">
            <thead>
              <tr>
                <td />
                {signals.readers.map((reader) => (
                  <th key={reader.read_by} scope="col">
                    {t(`status.signals.by.${reader.read_by}` as TextKey)}
                  </th>
                ))}
              </tr>
            </thead>
            {groups.map((group) => (
              <tbody key={group.title}>
                <tr>
                  <th className="signals-group" colSpan={signals.readers.length + 1} scope="colgroup">
                    {t(`status.signals.${group.title}` as TextKey)}
                  </th>
                </tr>
                {group.rows.map((row) => (
                  <tr key={row.key}>
                    <th scope="row">{t(`status.signals.row.${row.key}` as TextKey)}</th>
                    {signals.readers.map((reader) => (
                      <td key={reader.read_by}>{row.value(reader)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
          {skipped.length > 0 && (
            <div className="small">
              <p>{t('status.signals.skipped')}</p>
              <ul className="quality-moves">
                {skipped.map(([reason, count]) => (
                  <li key={reason}>
                    {t(`status.signals.why.${reason}` as TextKey)}: {number(count)}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </section>
  )
}
