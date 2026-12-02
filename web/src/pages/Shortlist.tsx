import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, type Api, type RankedCandidate } from '../api/client'
import { Waiting } from '../components/Waiting'
import { ScoreRing } from '../components/ScoreRing'
import { useApi } from '../api/context'
import { useI18n } from '../i18n/context'
import { usePosting, type ShortlistSnapshot } from '../posting/context'
import { shownDetail } from '../lib/detail'
import { waitsForPerson, warnedYears } from '../lib/note'

// How many candidates the shortlist shows before "show all".
export const TOP = 5

// The evidence line of a candidate: the quote of the first requirement that
// was met, required ones first (a partial one when none was met).
function bestQuote(candidate: RankedCandidate) {
  const found = (status: string) =>
    candidate.judgements.find(
      (j) => j.status === status && j.quote.trim() !== '' && j.importance === 'required',
    ) ??
    candidate.judgements.find((j) => j.status === status && j.quote.trim() !== '')
  return found('met') ?? found('partial') ?? null
}

// The requirements whose met carries a warning (years stated apart from the
// thing): the list is where candidates are sifted, so it says so too and not
// only the card.
function toCheck(candidate: RankedCandidate) {
  return candidate.judgements.filter((j) => waitsForPerson(j.note)).map((j) => j.skill)
}

// A person has answered every warned requirement of this candidate.
function allChecked(candidate: RankedCandidate) {
  const warned = candidate.judgements.filter((j) => warnedYears(j.note))
  return warned.length > 0 && warned.every((j) => !waitsForPerson(j.note))
}

export function Shortlist({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const { t, number } = useI18n()
  const { postingId, snapshots } = usePosting()
  // What this visit has read; the snapshot kept from an earlier visit fills
  // in until it arrives.
  const [data, setData] = useState<ShortlistSnapshot | null>(null)
  const [error, setError] = useState<{ postingId: string; text: string } | null>(null)
  const [showAll, setShowAll] = useState(false)
  // Whose CVs are listed lives in the address (?scope=applicants), so the
  // card of a candidate and the way back keep it.
  const [params, setParams] = useSearchParams()
  const applicantsOnly = params.get('scope') === 'applicants'

  useEffect(() => {
    if (postingId === null) return
    let current = true
    const started = performance.now()
    Promise.all([api.readPosting(postingId), api.readRanking(postingId)])
      .then(([posting, ranking]) => {
        if (!current) return
        const read = {
          postingId,
          posting,
          ranking,
          seconds: (performance.now() - started) / 1000,
        }
        snapshots.set(read)
        setData(read)
      })
      .catch((failure: unknown) => {
        if (!current) return
        const text =
          failure instanceof ApiError && failure.unreachable
            ? t('common.error.network')
            : t('common.error.server', {
                detail: shownDetail(failure instanceof Error ? failure.message : String(failure), t),
              })
        setError({ postingId, text })
      })
    return () => {
      current = false
    }
  }, [api, postingId, snapshots, t])

  if (postingId === null) {
    return (
      <section className="card stack">
        <h1 className="h1">{t('shortlist.title')}</h1>
        <h2 className="h2">{t('shortlist.none.title')}</h2>
        <p className="muted">{t('shortlist.none.text')}</p>
        <div>
          <Link className="btn primary" to="/">
            {t('shortlist.none.go')}
          </Link>
        </div>
      </section>
    )
  }

  const fresh = data?.postingId === postingId ? data : null
  // An earlier read of this posting shows at once while a new one is made.
  const loaded = fresh ?? snapshots.get(postingId) ?? null
  const refreshing = loaded !== null && fresh === null
  const failed = error?.postingId === postingId ? error : null

  if (failed && loaded === null) {
    return (
      <div className="stack-lg">
        <h1 className="h1">{t('shortlist.title')}</h1>
        <p className="notice bad" role="alert">
          {failed.text}
        </p>
      </div>
    )
  }
  if (loaded === null) {
    return (
      <div className="stack-lg">
        <h1 className="h1">{t('shortlist.title')}</h1>
        <Waiting message={t('shortlist.loading')} postingId={postingId} />
      </div>
    )
  }

  const { posting, ranking, seconds } = loaded
  // The ranking is read for the whole pool; the cut keeps the same order.
  const candidates = applicantsOnly
    ? ranking.candidates.filter((c) => c.applied)
    : ranking.candidates
  const scopeSuffix = applicantsOnly ? '?scope=applicants' : ''
  const shown = showAll ? candidates : candidates.slice(0, TOP)
  // The method box tells how the whole list was made: every CV of the pool
  // was read, also when the list is cut to the applicants.
  const pool = ranking.candidates
  const claims = pool.flatMap((c) => c.judgements).filter((j) => j.status !== 'unknown')
  const quoted = claims.filter((j) => j.quote.trim() !== '')

  return (
    <div className="stack-lg">
      <div className="stack">
        {posting.title && <span className="chip ok self-start">{posting.title}</span>}
        <h1 className="h1">
          {candidates.length === 0 ? t('shortlist.title') : t('shortlist.top', { count: number(Math.min(TOP, candidates.length)) })}
        </h1>
        <p className="lead">
          {applicantsOnly
            ? t('shortlist.introApplicants', {
                count: number(candidates.length),
                total: number(pool.length),
              })
            : t('shortlist.intro', { total: number(pool.length) })}
        </p>
        {ranking.applicants > 0 && (
          <div className="row" role="group" aria-label={t('shortlist.scope.label')}>
            <button
              type="button"
              className={applicantsOnly ? 'btn ghost small' : 'btn primary small'}
              aria-pressed={!applicantsOnly}
              onClick={() => setParams({})}
            >
              {t('shortlist.scope.all', { count: number(ranking.candidates.length) })}
            </button>
            <button
              type="button"
              className={applicantsOnly ? 'btn primary small' : 'btn ghost small'}
              aria-pressed={applicantsOnly}
              onClick={() => setParams({ scope: 'applicants' })}
            >
              {t('shortlist.scope.applicants', { count: number(ranking.applicants) })}
            </button>
          </div>
        )}
        {refreshing && !failed && (
          <p className="muted small" role="status">
            {t('shortlist.refreshing')}
          </p>
        )}
      </div>

      {failed && (
        <p className="notice bad" role="alert">
          {failed.text} {t('shortlist.refreshFailed')}
        </p>
      )}

      {!posting.approved && (
        <section role="note" className="warn-note">
          <span className="warn-mark" aria-hidden="true">
            !
          </span>
          <div className="stack">
            <strong>{t('shortlist.unapproved.title')}</strong>
            <span>{t('shortlist.unapproved.text')}</span>
            <Link to="/">{t('shortlist.unapproved.go')}</Link>
          </div>
        </section>
      )}

      {candidates.length === 0 ? (
        <p className="card muted">{t('shortlist.emptyPool')}</p>
      ) : (
        <div className="split">
          <div className="grow stack">
            <ol className="list">
              {shown.map((candidate) => {
                const required = candidate.judgements.filter((j) => j.importance === 'required')
                const metRequired = required.filter((j) => j.status === 'met').length
                const unknown = candidate.judgements.filter((j) => j.status === 'unknown').length
                const met = candidate.judgements.filter((j) => j.status === 'met')
                const quote = bestQuote(candidate)
                const check = toCheck(candidate)
                return (
                  <li key={candidate.pseudonym} className="card candidate">
                    <ScoreRing score={candidate.score} />
                    <div className="stack tight grow">
                      <div className="row">
                        <span className="mono strong">{candidate.pseudonym}</span>
                        {candidate.applied && <span className="chip ok">{t('shortlist.applied')}</span>}
                        {candidate.partly_read && (
                          <span
                            className="chip warn"
                            title={t('shortlist.partly.note')}
                            aria-label={t('shortlist.partly.note')}
                          >
                            {t('shortlist.partly.chip')}
                          </span>
                        )}
                        {candidate.dates_apart && (
                          <span
                            className="chip warn"
                            title={t('shortlist.apart.note')}
                            aria-label={t('shortlist.apart.note')}
                          >
                            {t('shortlist.apart.chip')}
                          </span>
                        )}
                        {check.length > 0 && (
                          <span
                            className="chip warn"
                            title={t('shortlist.check.note')}
                            aria-description={t('shortlist.check.note')}
                          >
                            {t('shortlist.check.chip', { skills: check.join(', ') })}
                          </span>
                        )}
                        {allChecked(candidate) && (
                          <span className="chip ok">{t('shortlist.check.done')}</span>
                        )}
                        {required.length > 0 && (
                          <span className={metRequired === required.length ? 'chip ok' : 'chip warn'}>
                            {t('shortlist.required', {
                              met: number(metRequired),
                              total: number(required.length),
                            })}
                          </span>
                        )}
                        {unknown > 0 && (
                          <span className="chip warn">
                            {t('shortlist.unknown', { count: number(unknown) })}
                          </span>
                        )}
                      </div>
                      <p className="line" translate="no">
                        {met.length > 0
                          ? t('shortlist.met', { skills: met.map((j) => j.skill).join(', ') })
                          : t('shortlist.noneMet')}
                      </p>
                      {quote && (
                        <p className="muted small" translate="no">
                          {t('shortlist.quote', { quote: quote.quote, skill: quote.skill })}
                        </p>
                      )}
                    </div>
                    <Link
                      className="btn ghost small"
                      to={`/candidate/${encodeURIComponent(candidate.pseudonym)}${scopeSuffix}`}
                      aria-label={t('shortlist.card.label', { pseudonym: candidate.pseudonym })}
                    >
                      {t('shortlist.card')}
                    </Link>
                  </li>
                )
              })}
            </ol>
            {candidates.length > TOP && (
              <button
                type="button"
                className="btn ghost self-start"
                onClick={() => setShowAll((value) => !value)}
              >
                {showAll
                  ? t('shortlist.showTop', { count: number(TOP) })
                  : t('shortlist.showAll', { total: number(candidates.length) })}
              </button>
            )}
          </div>

          <aside className="card stack side" aria-label={t('shortlist.how.title')}>
            <h2 className="h2">{t('shortlist.how.title')}</h2>
            <ol className="steps">
              <li>{t('shortlist.how.scan', { count: number(pool.length) })}</li>
              <li>
                {t('shortlist.how.score', {
                  candidates: number(pool.length),
                  requirements: number(posting.requirements.length),
                })}
              </li>
              <li className="steps-last">
                {t('shortlist.how.evidence', {
                  claims: number(claims.length),
                  quoted: number(quoted.length),
                })}
              </li>
            </ol>
            <p className="muted small">
              {t('shortlist.how.weights', {
                required: number(posting.weights.required),
                preferred: number(posting.weights.preferred),
              })}
            </p>
            <p className="muted small">
              {t('shortlist.how.time', { seconds: number(Math.round(seconds)) })}
            </p>
          </aside>
        </div>
      )}
    </div>
  )
}
