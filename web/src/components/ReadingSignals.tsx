// How the postings people upload are read, on the System page above the
// developer's measures: for each reader what the latest postings gave and what a person
// had to correct before confirming. The measures compare with a list written
// in advance, these numbers need none, so a new kind of posting that is read
// badly shows here first. Numbers only (`GET /reading-signals`).
import { useEffect, useState } from 'react'
import { ApiError, type Api, type ReadingSignals as Signals } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { signalGroups } from '../lib/signalRows'
import { InfoTip } from './InfoTip'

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

  const groups = signalGroups({ t, number })
  const skipped = Object.entries(signals.skipped)

  return (
    <section className="card stack" aria-labelledby="signals-title">
      <div className="title-row tip-anchor">
        <h2 id="signals-title" className="h2">
          {t('status.signals.title')}
        </h2>
        <InfoTip label={t('status.signals.title')}>{t('status.signals.text')}</InfoTip>
      </div>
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
