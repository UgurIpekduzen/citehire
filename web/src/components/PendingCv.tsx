import { useState } from 'react'
import { ApiError, type Api, type PendingCv as Pending } from '../api/client'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { Coded } from './Coded'
import { CvText } from './CvText'

// A newer CV an application brought for a person already in the pool. The
// card stays the kept CV's until a person reads the two texts side by side
// and takes the newer one or turns it down; nothing ranks the newer text
// before that. Both texts come without identity.
export function PendingCv({
  api,
  pseudonym,
  onDecided,
}: {
  api: Api
  pseudonym: string
  onDecided: () => void
}) {
  const { t } = useI18n()
  const [shown, setShown] = useState<Pending | null>(null)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  const failed = (failure: unknown) =>
    setProblem(
      failure instanceof ApiError && failure.unreachable
        ? t('common.error.network')
        : t('common.error.server', {
            detail: shownDetail(failure instanceof Error ? failure.message : String(failure), t),
          }),
    )

  const compare = async () => {
    setBusy(true)
    setProblem(null)
    try {
      setShown(await api.readPendingCv(pseudonym))
    } catch (failure) {
      failed(failure)
    } finally {
      setBusy(false)
    }
  }

  const decide = async (take: boolean) => {
    setBusy(true)
    setProblem(null)
    try {
      await api.decidePendingCv(pseudonym, take)
      setShown(null)
      onDecided()
    } catch (failure) {
      failed(failure)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card stack" aria-labelledby="pending-title">
      <h2 id="pending-title" className="h2">
        {t('candidate.pending.title')}
      </h2>
      <p className="notice bad">{t('candidate.pending.notice')}</p>
      {shown === null ? (
        <div>
          <button type="button" className="btn ghost small" disabled={busy} onClick={compare}>
            {t('candidate.pending.compare')}
          </button>
        </div>
      ) : (
        <>
          <div className="split">
            <div className="grow stack">
              <h3 className="label">{t('candidate.pending.kept')}</h3>
              <pre className="content" translate="no">
                <CvText text={shown.content} />
              </pre>
            </div>
            <div className="grow stack">
              <h3 className="label">{t('candidate.pending.newer')}</h3>
              <pre className="content" translate="no">
                <CvText text={shown.newer} />
              </pre>
            </div>
          </div>
          <p className="muted small">{t('candidate.pending.effect')}</p>
          <div className="row">
            <button type="button" className="btn primary compact" disabled={busy} onClick={() => decide(true)}>
              {t('candidate.pending.take')}
            </button>
            <button type="button" className="btn ghost small" disabled={busy} onClick={() => decide(false)}>
              {t('candidate.pending.refuse')}
            </button>
          </div>
        </>
      )}
      {problem && (
        <p className="notice bad" role="alert">
          <Coded text={problem} />
        </p>
      )}
    </section>
  )
}
