import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError, type Api, type RankedCandidate } from '../api/client'
import { InfoTip } from '../components/InfoTip'
import { TipChip } from '../components/TipChip'
import { reserveTip } from '../lib/reserveTip'
import { quotePart } from '../lib/quotePart'
import { Waiting } from '../components/Waiting'
import { ScoreRing } from '../components/ScoreRing'
import { useApi } from '../api/context'
import { useI18n } from '../i18n/context'
import { usePosting, type ShortlistSnapshot } from '../posting/context'
import { bestStatus, units } from '../lib/alternatives'
import { shownDetail } from '../lib/detail'
import { waitsForPerson, warnedYears } from '../lib/note'
import type { TextKey } from '../locales'
import { Coded } from '../components/Coded'

// How many candidates the shortlist shows before "show all".
export const TOP = 5

// Which candidates the list shows by a person's setting aside: every one,
// the ones not set aside (the shortlist itself, the default) or only those
// set aside. It lives in the address (?view=), next to ?scope=.
type View = 'all' | 'short' | 'reserve'
const VIEWS: readonly View[] = ['all', 'short', 'reserve']
const VIEW_LABEL: Record<View, TextKey> = {
  all: 'shortlist.view.all',
  short: 'shortlist.view.short',
  reserve: 'shortlist.view.reserve',
}

function viewOf(value: string | null): View {
  return value === 'all' || value === 'reserve' ? value : 'short'
}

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
  const { t, number, lang } = useI18n()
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
  const view = viewOf(params.get('view'))

  // Change one part of the address and keep the other; the default of each
  // is left out, so the plain address is the shortlist of the whole pool.
  function choose(scope: 'applicants' | null, next: View) {
    const query: Record<string, string> = {}
    if (scope) query.scope = scope
    if (next !== 'short') query.view = next
    setParams(query)
  }

  useEffect(() => {
    if (postingId === null) return
    let current = true
    Promise.all([api.readPosting(postingId), api.readRanking(postingId)])
      .then(([posting, ranking]) => {
        if (!current) return
        const read = { postingId, posting, ranking }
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
          <Coded text={failed.text} />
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

  const { posting, ranking } = loaded
  // The ranking is read for the whole pool; the cuts keep the same order.
  const inScope = applicantsOnly
    ? ranking.candidates.filter((c) => c.applied)
    : ranking.candidates
  const reserved = inScope.filter((c) => c.reserve)
  const perView: Record<View, RankedCandidate[]> = {
    all: inScope,
    short: inScope.filter((c) => !c.reserve),
    reserve: reserved,
  }
  const candidates = perView[view]
  // The card keeps both parts of the address, so its way back finds the
  // same list.
  const query = params.toString()
  const cardSuffix = query === '' ? '' : `?${query}`
  // The shortlist itself is cut to the top; "all" and the reserves are lists
  // a person asked for whole.
  const cut = view === 'short' && !showAll
  const shown = cut ? candidates.slice(0, TOP) : candidates
  // The choice of view shows once anyone of the pool is set aside.
  const anyReserve = ranking.candidates.some((c) => c.reserve)
  // Every CV of the pool was read, also when the list is cut to the
  // applicants.
  const pool = ranking.candidates
  // A claim with no quote is shown as unknown on the card; the critic drops
  // such claims, so this says something only when one got through.
  const unquoted = pool
    .flatMap((c) => c.judgements)
    .filter((j) => j.status !== 'unknown' && j.quote.trim() === '').length
  const share = Math.round(posting.weights.similarity * 100)

  return (
    <div className="stack-lg">
      <div className="stack">
        {posting.title && <span className="chip ok self-start">{posting.title}</span>}
        <h1 className="h1">
          {view === 'reserve'
            ? t('shortlist.view.reserveTitle')
            : view === 'all' || showAll
              ? t('shortlist.view.allTitle')
              : candidates.length === 0
                ? t('shortlist.title')
                : t('shortlist.top', { count: number(Math.min(TOP, candidates.length)) })}
        </h1>
        {/* A div, as the (i) note holds a list, which a paragraph may not. */}
        <div className="lead">
          {applicantsOnly
            ? t('shortlist.introApplicants', {
                count: number(candidates.length),
                total: number(pool.length),
              })
            : t('shortlist.intro', { total: number(pool.length) })}{' '}
          {t('shortlist.privacy')}{' '}
          <InfoTip label={t('shortlist.score.title')} title={t('shortlist.score.title')}>
            <ul className="info-points">
              <li>{t('shortlist.score.credit')}</li>
              <li>{t('shortlist.score.none')}</li>
              <li>
                {t('shortlist.score.weights', {
                  required: number(posting.weights.required),
                  preferred: number(posting.weights.preferred),
                })}
              </li>
              {share > 0 && <li>{t('shortlist.score.similarity', { share: number(share) })}</li>}
              <li>{t('shortlist.score.same')}</li>
            </ul>
          </InfoTip>
        </div>
        {ranking.applicants > 0 && (
          <div className="row" role="group" aria-label={t('shortlist.scope.label')}>
            <button
              type="button"
              className={applicantsOnly ? 'btn ghost small' : 'btn primary small'}
              aria-pressed={!applicantsOnly}
              onClick={() => choose(null, view)}
            >
              {t('shortlist.scope.all', { count: number(ranking.candidates.length) })}
            </button>
            <button
              type="button"
              className={applicantsOnly ? 'btn primary small' : 'btn ghost small'}
              aria-pressed={applicantsOnly}
              onClick={() => choose('applicants', view)}
            >
              {t('shortlist.scope.applicants', { count: number(ranking.applicants) })}
            </button>
          </div>
        )}
        {anyReserve && (
          <div className="row" role="group" aria-label={t('shortlist.view.label')}>
            {VIEWS.map((each) => (
              <button
                key={each}
                type="button"
                className={each === view ? 'btn primary small' : 'btn ghost small'}
                aria-pressed={each === view}
                onClick={() => choose(applicantsOnly ? 'applicants' : null, each)}
              >
                {t(VIEW_LABEL[each], { count: number(perView[each].length) })}
              </button>
            ))}
          </div>
        )}
        {view === 'reserve' && anyReserve && (
          <p className="muted small">{t('shortlist.view.reserveNote')}</p>
        )}
        {refreshing && !failed && (
          <p className="muted small" role="status">
            {t('shortlist.refreshing')}
          </p>
        )}
      </div>

      {failed && (
        <p className="notice bad" role="alert">
          <Coded text={failed.text} /> {t('shortlist.refreshFailed')}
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

      {unquoted > 0 && (
        <p className="notice warn" role="status">
          {t('shortlist.unquoted', { count: number(unquoted) })}
        </p>
      )}

      {candidates.length === 0 ? (
        <p className="card muted">
          {view === 'reserve' ? t('shortlist.view.reserveEmpty') : t('shortlist.emptyPool')}
        </p>
      ) : (
        <div className="stack">
          <ol className="list">
            {shown.map((candidate) => {
              // A group of alternatives counts once, as in the score.
              const counted = units(candidate.judgements).map((unit) => ({
                importance: unit[0].importance,
                status: bestStatus(unit.map((j) => j.status)),
              }))
              const required = counted.filter((u) => u.importance === 'required')
              const metRequired = required.filter((u) => u.status === 'met').length
              const unknown = counted.filter((u) => u.status === 'unknown').length
              const met = candidate.judgements.filter((j) => j.status === 'met')
              const partial = candidate.judgements.filter((j) => j.status === 'partial')
              const quote = bestQuote(candidate)
              const check = toCheck(candidate)
              return (
                <li key={candidate.pseudonym} className="card candidate">
                  <ScoreRing score={candidate.score} />
                  <div className="stack tight grow">
                    <div className="row">
                      <span className="mono strong">{candidate.pseudonym}</span>
                      {candidate.applied && (
                        <TipChip kind="ok" tip={t('shortlist.applied.tip')}>
                          {t('shortlist.applied')}
                        </TipChip>
                      )}
                      {candidate.reserve && view !== 'reserve' && (
                        <TipChip kind="reserve" tip={reserveTip(t, lang, candidate.reserve)}>
                          {t('shortlist.reserve')}
                        </TipChip>
                      )}
                      {candidate.duplicate_of && (
                        <span
                          className="chip warn"
                          data-tip={t('shortlist.duplicate.note', { pseudonym: candidate.duplicate_of })}
                          aria-description={t('shortlist.duplicate.note', {
                            pseudonym: candidate.duplicate_of,
                          })}
                        >
                          {t('shortlist.duplicate', { pseudonym: candidate.duplicate_of })}
                        </span>
                      )}
                      {candidate.partly_read && (
                        <span
                          className="chip warn"
                          data-tip={t('shortlist.partly.note')}
                          aria-label={t('shortlist.partly.note')}
                        >
                          {t('shortlist.partly.chip')}
                        </span>
                      )}
                      {candidate.dates_apart && (
                        <span
                          className="chip warn"
                          data-tip={t('shortlist.apart.note')}
                          aria-label={t('shortlist.apart.note')}
                        >
                          {t('shortlist.apart.chip')}
                        </span>
                      )}
                      {check.length > 0 && (
                        <span
                          className="chip warn"
                          data-tip={t('shortlist.check.note')}
                          aria-description={t('shortlist.check.note')}
                        >
                          {t('shortlist.check.chip', { skills: check.join(', ') })}
                        </span>
                      )}
                      {allChecked(candidate) && (
                        <span className="chip ok">{t('shortlist.check.done')}</span>
                      )}
                      {required.length > 0 && (
                        <TipChip
                          kind={metRequired === required.length ? 'ok' : 'warn'}
                          tip={t('shortlist.required.tip', {
                            met: number(metRequired),
                            total: number(required.length),
                          })}
                        >
                          {t('shortlist.required', {
                            met: number(metRequired),
                            total: number(required.length),
                          })}
                        </TipChip>
                      )}
                      {unknown > 0 && (
                        <TipChip kind="warn" tip={t('shortlist.unknown.tip')}>
                          {t('shortlist.unknown', { count: number(unknown) })}
                        </TipChip>
                      )}
                    </div>
                    <p className="line" translate="no">
                      {met.length > 0
                        ? t('shortlist.met', { skills: met.map((j) => j.skill).join(', ') })
                        : partial.length > 0
                          ? t('shortlist.partial', { skills: partial.map((j) => j.skill).join(', ') })
                          : t('shortlist.noneMet')}
                    </p>
                    {quote && (
                      <p className="muted small quote-line" translate="no" data-tip={quote.quote}>
                        {t('shortlist.quote', { quote: quotePart(quote.quote), skill: quote.skill })}
                      </p>
                    )}
                  </div>
                  <Link
                    className="btn ghost small"
                    to={`/candidate/${encodeURIComponent(candidate.pseudonym)}${cardSuffix}`}
                    aria-label={t('shortlist.card.label', { pseudonym: candidate.pseudonym })}
                  >
                    {t('shortlist.card')}
                  </Link>
                </li>
              )
            })}
          </ol>
          {view === 'short' && candidates.length > TOP && (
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
      )}
    </div>
  )
}
