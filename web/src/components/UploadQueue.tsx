import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'

// How far a file of a batch has come.
export type QueueState = 'waiting' | 'reading' | 'added' | 'updated' | 'known' | 'failed' | 'skipped'

export type QueueItem = { id: number; name: string; state: QueueState; reason?: string }

const CHIP: Record<QueueState, string> = {
  waiting: 'chip',
  reading: 'chip warn',
  added: 'chip ok',
  updated: 'chip ok',
  known: 'chip',
  failed: 'chip bad',
  skipped: 'chip',
}

// The files of a batch, one line each, with how many are done. It scrolls in
// its own box, so a folder of hundreds does not stretch the page.
export function UploadQueue({
  items,
  seconds,
  onClear,
  busy,
}: {
  items: readonly QueueItem[]
  seconds: number
  onClear: () => void
  busy: boolean
}) {
  const { t, number } = useI18n()
  if (items.length === 0) return null
  const finished = items.filter((item) => !['waiting', 'reading'].includes(item.state)).length
  return (
    <div className="stack tight" aria-labelledby="queue-title" role="group">
      <div className="row queue-head">
        <strong id="queue-title">
          {t('pool.add.progress', { done: number(finished), total: number(items.length) })}
        </strong>
        {!busy && (
          <button type="button" className="btn ghost compact" onClick={onClear}>
            {t('pool.add.clear')}
          </button>
        )}
      </div>
      <progress
        className="queue-bar"
        value={finished}
        max={items.length}
        aria-label={t('pool.add.progress', { done: number(finished), total: number(items.length) })}
      />
      <ol className="queue scroll-y scroll-queue" tabIndex={0} aria-label={t('pool.add.queue')}>
        {items.map((item) => (
          <li key={item.id}>
            <span className="queue-name" translate="no">
              {item.name}
            </span>
            <span className={CHIP[item.state]}>
              {item.state === 'reading'
                ? t('pool.add.state.readingFor', { seconds: number(seconds) })
                : t(`pool.add.state.${item.state}` as TextKey)}
            </span>
            {item.reason && <span className="muted small">{item.reason}</span>}
          </li>
        ))}
      </ol>
    </div>
  )
}
