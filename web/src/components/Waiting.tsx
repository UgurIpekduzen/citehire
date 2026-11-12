import { useEffect, useState } from 'react'
import { useApi } from '../api/context'
import type { Progress } from '../api/client'
import { useI18n } from '../i18n/context'

// The height of one row of the best list: rows are placed by position, so
// a change of order slides them instead of redrawing the list.
const ROW_PX = 48

// How often the count of judged CVs is read while the model works.
export const POLL_MS = 1000

// The wait of a long model call. The call itself answers once, when it is
// done, so the bar cannot know its progress from it. With a posting the
// page asks the API how many CVs are judged so far: until the first one
// is done the bar only loops (the page has not hung), then it fills in
// proportion to the CVs judged. Below it stand the best candidates among
// the CVs judged so far: provisional, as the note says.
export function Waiting({
  message,
  postingId = null,
}: {
  message: string
  postingId?: string | null
}) {
  const { t, number } = useI18n()
  const api = useApi()
  const [progress, setProgress] = useState<Progress | null>(null)

  useEffect(() => {
    if (postingId === null) return
    let current = true
    const read = () => {
      api
        .readProgress(postingId)
        .then((found) => {
          if (current) setProgress(found)
        })
        // A missed reading is only a missed frame of the counter.
        .catch(() => undefined)
    }
    read()
    const timer = window.setInterval(read, POLL_MS)
    return () => {
      current = false
      window.clearInterval(timer)
    }
  }, [api, postingId])

  const known = progress !== null && progress.total > 0
  const filling = known && progress.done > 0
  const percent = filling ? Math.round((progress.done / progress.total) * 100) : 0

  return (
    <div className="waiting">
      <p className="muted" role="status">
        {message}
      </p>
      {known && (
        <p className="waiting-count mono">
          {t('common.waiting.progress', { done: progress.done, total: progress.total })}
        </p>
      )}
      <div
        className="waiting-track"
        role={filling ? 'progressbar' : undefined}
        aria-label={filling ? message : undefined}
        aria-valuemin={filling ? 0 : undefined}
        aria-valuemax={filling ? 100 : undefined}
        aria-valuenow={filling ? percent : undefined}
        aria-hidden={filling ? undefined : true}
      >
        {filling ? (
          <div className="waiting-fill" style={{ width: `${percent}%` }} />
        ) : (
          <div className="waiting-bar" />
        )}
      </div>
      {progress !== null && progress.best.length > 0 && (
        <section className="waiting-best" aria-label={t('common.waiting.best.title')}>
          <h2 className="waiting-best-title">{t('common.waiting.best.title')}</h2>
          <ol className="waiting-best-list" style={{ height: `${progress.best.length * ROW_PX}px` }}>
            {progress.best.map((item, index) => (
              <li
                key={item.pseudonym}
                className="waiting-best-row"
                style={{ transform: `translateY(${index * ROW_PX}px)`, height: `${ROW_PX - 8}px` }}
              >
                <span className="waiting-best-rank">{index + 1}</span>
                <span className="mono waiting-best-name">{item.pseudonym}</span>
                <span className="muted small">
                  {t('common.waiting.best.met', { met: number(item.met), total: number(item.total) })}
                </span>
                <span className="waiting-best-score">{number(item.score * 100, 0)}</span>
              </li>
            ))}
          </ol>
          <p className="muted small">{t('common.waiting.best.note')}</p>
        </section>
      )}
    </div>
  )
}
