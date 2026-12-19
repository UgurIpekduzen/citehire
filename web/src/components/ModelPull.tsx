// The download of a model the model server does not have, started on the
// System page (`POST /models/{role}/pull`). The page named the command that
// downloads it until 2026-12-04; a person now starts it here and watches it
// go. The page reads the progress; this shows it and the button.
import type { Pull } from '../api/client'
import { useI18n } from '../i18n/context'

// A size in gigabytes with one decimal, in the page's language.
function gigabytes(bytes: number, number: (value: number) => string): string {
  return number(Math.round((bytes / 1024 ** 3) * 10) / 10)
}

export function ModelPull({
  pull,
  canStart,
  onStart,
}: {
  // What the server said of this model's download; null before it answered.
  pull: Pull | null
  // A download needs the API key; without it the button is not offered.
  canStart: boolean
  onStart: () => void
}) {
  const { t, number } = useI18n()
  if (pull?.state === 'pulling') {
    const known = pull.total > 0
    return (
      <div className="model-pull" role="status">
        <progress
          max={known ? pull.total : undefined}
          value={known ? pull.completed : undefined}
          aria-label={t('status.pull.label', { name: pull.name })}
        />
        <span className="small">
          {known
            ? t('status.pull.progress', {
                done: gigabytes(pull.completed, number),
                total: gigabytes(pull.total, number),
                percent: number(Math.floor((pull.completed / pull.total) * 100)),
              })
            : t('status.pull.starting')}
        </span>
      </div>
    )
  }
  // One download runs at a time; this one starts by itself.
  if (pull?.state === 'queued') {
    return (
      <p className="small model-pull" role="status">
        {t('status.pull.queued')}
      </p>
    )
  }
  if (pull?.state === 'done') {
    return (
      <p className="small model-pull" role="status">
        {t('status.pull.done')}
      </p>
    )
  }
  if (!canStart) return <p className="small muted model-pull">{t('status.pull.needsKey')}</p>
  return (
    <div className="model-pull">
      {pull?.state === 'failed' && (
        <span className="small bad-text" role="alert">
          {t('status.pull.failed')}
        </span>
      )}
      <button type="button" className="btn ghost compact" onClick={onStart}>
        {t(pull?.state === 'failed' ? 'status.pull.again' : 'status.pull.start')}
      </button>
    </div>
  )
}
