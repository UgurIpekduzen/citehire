// The card of one candidate for the job picked: why the score is what it
// is. A head with the score, the code and the things a person does here
// (ask about the candidate, set them aside for later, propose an
// interview); a strip with the parts of
// the score and one with the interviews; then the requirements beside the CV
// with the identity taken out, as tall as the window, so a requirement picked
// on the left shows its quote in the CV on the right. Nothing here shows an
// identity value, and nothing claimed is shown without its quote.
import { Fragment, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { ApiError, type Api, type Card, type Judgement, type Posting } from '../api/client'
import { AskPanel, type Exchange } from '../components/AskPanel'
import { TipChip } from '../components/TipChip'
import { CATEGORIES } from '../lib/categories'
import { examples } from '../lib/examples'
import { InterviewStrip } from '../components/InterviewStrip'
import { PendingCv } from '../components/PendingCv'
import { ReserveDialog } from '../components/ReserveDialog'
import { RoleNote } from '../components/RoleNote'
import { ScoreRing } from '../components/ScoreRing'
import { Waiting } from '../components/Waiting'
import { YearsCheck } from '../components/YearsCheck'
import { reserveTip } from '../lib/reserveTip'
import { useRole } from '../role/context'
import { useApi } from '../api/context'
import { useI18n } from '../i18n/context'
import { units } from '../lib/alternatives'
import { candidateReport } from '../lib/candidateReport'
import { saveFile } from '../lib/report'
import { shownDetail } from '../lib/detail'
import { useAuth } from '../auth/context'
import { asInCv, segments } from '../lib/highlight'
import { shownNotes, warnedYears } from '../lib/note'
import { shownStatus } from '../lib/status'
import { visible } from '../lib/visible'
import type { TextKey } from '../locales'
import { usePosting } from '../posting/context'
import { Coded } from '../components/Coded'
import { CvText } from '../components/CvText'

interface Loaded {
  key: string
  card: Card
  posting: Posting
  content: string
}

type Status = Judgement['status']

// Each status its own colour: grey for unknown, so it is not taken for a
// partly met one.
const STATUS_CHIP: Record<Status, string> = {
  met: 'chip ok',
  partial: 'chip warn',
  not_met: 'chip bad',
  unknown: 'chip neutral',
}
const ORDER: readonly Status[] = ['met', 'partial', 'not_met', 'unknown']
const GROUPS = ['required', 'preferred'] as const

// The requirement picked when the card opens: the first one with a quote,
// in the order the list shows; none when nothing is met, so the CV opens
// without a note that it holds nothing.
function firstPick(items: readonly Judgement[]): number | null {
  for (const group of GROUPS) {
    const at = items.findIndex((i) => i.importance === group && shownStatus(i) !== 'unknown')
    if (at !== -1) return at
  }
  return null
}

export function Candidate({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const { t, number, lang } = useI18n()
  const { postingId } = usePosting()
  const { pseudonym = '' } = useParams()
  // Opened from the list cut to the applicants: the rank on the card is the
  // place in that list.
  const [search] = useSearchParams()
  const applicantsOnly = search.get('scope') === 'applicants'
  // The shortlist's address as it was (whose CVs, which view), for the way
  // back.
  const listQuery = search.toString()
  const [data, setData] = useState<Loaded | null>(null)
  const [error, setError] = useState<{ key: string; text: string } | null>(null)
  const [question, setQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  // The question on its way: shown in the talk, not left in the box.
  const [pending, setPending] = useState<string | null>(null)
  const [askOpen, setAskOpen] = useState(false)
  const [asked, setAsked] = useState<{ key: string; list: Exchange[] }>({ key: '', list: [] })
  const [problem, setProblem] = useState<string | null>(null)
  // The requirement picked (its place in the card's list) and the one status
  // the list is cut to, if any; both belong to one card.
  const [picked, setPicked] = useState<{ key: string; index: number | null } | null>(null)
  const [only, setOnly] = useState<{ key: string; status: Status | null }>({ key: '', status: null })
  const cvBox = useRef<HTMLPreElement | null>(null)
  // The window that sets the candidate aside, and a failed take-back.
  const [reserving, setReserving] = useState(false)
  const recruits = useRole().role === 'recruiter'
  const [unreserving, setUnreserving] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [reserveProblem, setReserveProblem] = useState<string | null>(null)
  const { forget } = useAuth()

  const key = `${postingId}/${pseudonym}/${applicantsOnly ? 'applicants' : 'all'}`
  // Counts a person's answers, so the card is read again after one.
  const [answers, setAnswers] = useState(0)

  useEffect(() => {
    if (postingId === null) return
    let current = true
    Promise.all([api.readCard(postingId, pseudonym, applicantsOnly), api.readPosting(postingId), api.readCv(pseudonym)])
      .then(([card, posting, cv]) => {
        if (current) setData({ key, card, posting, content: cv.content })
      })
      .catch((failure: unknown) => {
        if (!current) return
        const text =
          failure instanceof ApiError && failure.unreachable
            ? t('common.error.network')
            : t('common.error.server', {
                detail: shownDetail(failure instanceof Error ? failure.message : String(failure), t),
              })
        setError({ key, text })
      })
    return () => {
      current = false
    }
  }, [api, postingId, pseudonym, applicantsOnly, key, t, answers])

  const loaded = data?.key === key ? data : null
  const pick = loaded === null ? null : picked?.key === key ? picked.index : firstPick(loaded.card.items)

  // The quote of the requirement picked is brought into the middle of the CV
  // box; only the box scrolls, never the page (on a phone the CV is below).
  useEffect(() => {
    const box = cvBox.current
    const mark = box?.querySelector<HTMLElement>('mark.current')
    if (!box || !mark) return
    box.scrollTop = Math.max(0, mark.offsetTop - box.clientHeight / 2)
  }, [pick, loaded])

  if (postingId === null) {
    return (
      <section className="card stack">
        <h1 className="h1">{t('candidate.title')}</h1>
        <h2 className="h2">{t('candidate.none.title')}</h2>
        <p className="muted">{t('candidate.none.text')}</p>
        <div>
          <Link className="btn primary" to="/">
            {t('candidate.none.go')}
          </Link>
        </div>
      </section>
    )
  }

  const back = (
    <Link className="back" to={`/shortlist${listQuery === '' ? '' : `?${listQuery}`}`}>
      {t('candidate.back')}
    </Link>
  )
  const failed = error?.key === key ? error : null

  if (failed) {
    return (
      <div className="stack-lg">
        {back}
        <p className="notice bad" role="alert">
          <Coded text={failed.text} />
        </p>
      </div>
    )
  }
  if (loaded === null) {
    return (
      <div className="stack-lg">
        {back}
        <Waiting message={t('candidate.loading')} postingId={postingId} />
      </div>
    )
  }

  const { card, posting, content } = loaded
  const exchanges = asked.key === key ? asked.list : []
  const statuses = card.items.map(shownStatus)
  const count = (status: Status) => statuses.filter((s) => s === status).length
  const met = count('met')
  const noneMet = met === 0 && count('partial') === 0
  // The statuses this card has, in the bar's order. A click on one (its
  // count under the bar, or its part of the bar) cuts the list to it; a
  // second click shows all again. With one status there is nothing to cut.
  const present = ORDER.filter((s) => count(s) > 0)
  const offerFilter = present.length > 1
  const showing = offerFilter && only.key === key ? only.status : null
  const shownRow = (index: number) => showing === null || statuses[index] === showing
  // A requirement the filter hides is not marked in the CV either.
  const shownPick = pick !== null && shownRow(pick) ? pick : null
  const required = card.items.filter((i) => i.importance === 'required')
  // A group of alternatives counts once, as in the score.
  const requiredUnits = units(required)
  const requiredMet = requiredUnits.filter((unit) => unit.some((i) => shownStatus(i) === 'met')).length
  const warned = card.items.flatMap((item, index) => (warnedYears(item.note) ? [index] : []))

  // The quotes to mark in the CV, one place for each requirement (an empty
  // one marks nothing) so a mark knows its requirement, then the quotes of
  // the answers given on this card.
  const quotes = [
    ...card.items.map((i, index) => (statuses[index] !== 'unknown' ? i.quote : '')),
    ...exchanges.filter((e) => e.answer.evidence !== '').map((e) => e.answer.evidence),
  ]
  const parts = segments(content, quotes, card.left_out ?? [])
  // The protected categories the CV states and the judge did not read, by
  // name, so the person knows such a line played no part.
  const leftOutNames = (card.left_out_categories ?? [])
    .map((c) => ((CATEGORIES as readonly string[]).includes(c) ? t(`job.category.${c}` as TextKey) : c))
    .join(', ')
  const nowhere = shownPick !== null && statuses[shownPick] === 'unknown'

  function choose(index: number) {
    setPicked({ key, index })
  }

  function toggleStatus(status: Status) {
    setOnly({ key, status: showing === status ? null : status })
  }

  function showWarned() {
    setOnly({ key, status: null })
    choose(warned[0])
    document.getElementById(`requirement-${warned[0]}`)?.scrollIntoView?.({ block: 'nearest' })
  }

  async function ask(event: FormEvent) {
    event.preventDefault()
    const text = question.trim()
    if (text === '') {
      setProblem(t('candidate.ask.empty'))
      return
    }
    setProblem(null)
    setAsking(true)
    setPending(text)
    setQuestion('')
    try {
      const answer = await api.askQuestion(postingId as string, pseudonym, text)
      setAsked((previous) => ({
        key,
        list: [...(previous.key === key ? previous.list : []), { question: text, answer }],
      }))
    } catch (failure) {
      // The question goes back to the box, so it can be sent again.
      setQuestion(text)
      setProblem(
        failure instanceof ApiError && failure.unreachable
          ? t('common.error.network')
          : t('common.error.server', {
              detail: shownDetail(failure instanceof Error ? failure.message : String(failure), t),
            }),
      )
    } finally {
      setAsking(false)
      setPending(null)
    }
  }

  // Take the candidate back from the reserves: it sends nothing and can be
  // done again, so it asks no question first.
  async function unreserve() {
    setUnreserving(true)
    setReserveProblem(null)
    try {
      await api.removeReserve(postingId as string, pseudonym)
      setAnswers((n) => n + 1)
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) forget()
      const detail = failure instanceof Error ? failure.message : String(failure)
      setReserveProblem(t('common.error.server', { detail: shownDetail(detail, t) }))
    } finally {
      setUnreserving(false)
    }
  }

  // The record is read when it is asked for, so it says what is true now.
  async function download() {
    setDownloading(true)
    setReserveProblem(null)
    try {
      const record = await api.readRecord(postingId as string, pseudonym)
      saveFile(`citehire-${pseudonym}.md`, candidateReport(card, posting, record, { t, number, lang }, { applicantsOnly }))
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) forget()
      const detail = failure instanceof Error ? failure.message : String(failure)
      setReserveProblem(t('common.error.server', { detail: shownDetail(detail, t) }))
    } finally {
      setDownloading(false)
    }
  }

  const share = Math.round(posting.weights.similarity * 100)
  // A candidate who meets none of the required requirements: setting aside
  // leads and proposing an interview stays, plain, also once set aside. A
  // person decides either.
  const noneRequired = required.length > 0 && requiredMet === 0
  const leadReserve = card.reserve == null && noneRequired

  return (
    <div className="pool-page cand-page">
      {back}

      <header className="card cand-head">
        <ScoreRing score={card.score} size="large" />
        <div className="cand-id">
          <div className="row">
            <h1 className="h1 mono">{card.pseudonym}</h1>
            <TipChip kind="neutral" tip={t('candidate.blind.tip')}>
              {t('candidate.blind')}
            </TipChip>
            <span className="chip ok">
              {t('candidate.rank', { rank: number(card.rank), total: number(card.pool_size) })}
            </span>
            {card.duplicate_of && (
              <Link
                className="chip warn chip-link"
                to={`/candidate/${encodeURIComponent(card.duplicate_of)}`}
                data-tip={t('candidate.duplicate.note', { pseudonym: card.duplicate_of })}
                aria-description={t('candidate.duplicate.note', { pseudonym: card.duplicate_of })}
              >
                {t('candidate.duplicate', { pseudonym: card.duplicate_of })}
              </Link>
            )}
            {card.dates_apart && (
              <TipChip kind="warn" tip={t('candidate.apart.tip')}>
                {t('candidate.apart.chip')}
              </TipChip>
            )}
            {card.pending_cv && (
              <TipChip kind="warn" tip={t('candidate.pending.tip')}>
                {t('candidate.pending.chip')}
              </TipChip>
            )}
            {card.reserve && (
              <TipChip kind="reserve" tip={reserveTip(t, lang, card.reserve)}>
                {t('candidate.reserve.chip')}
              </TipChip>
            )}
          </div>
          <span className="muted small">
            {card.title ? `${card.title} · ` : ''}
            {noneRequired
              ? t('candidate.head.noneRequired')
              : t('candidate.head.required', { met: number(requiredMet), total: number(requiredUnits.length) })}
          </span>
        </div>
        <div className="cand-actions">
          <button type="button" className="btn ghost" onClick={() => setAskOpen(true)}>
            {t('candidate.ask.open')}
          </button>
          <button type="button" className="btn ghost" disabled={downloading} onClick={() => void download()}>
            {t('candidate.record.download')}
          </button>
          {card.reserve ? (
            <button type="button" className="btn ghost" disabled={unreserving} onClick={() => void unreserve()}>
              {t('candidate.reserve.remove')}
            </button>
          ) : (
            !leadReserve && (
              <button type="button" className="btn ghost" onClick={() => setReserving(true)}>
                {t('candidate.reserve.open')}
              </button>
            )
          )}
          {recruits ? (
            <Link
              className={noneRequired ? 'btn ghost' : 'btn primary'}
              to={`/approvals?candidate=${encodeURIComponent(card.pseudonym)}${postingId ? `&posting=${encodeURIComponent(postingId)}` : ''}`}
              aria-describedby="invite-note"
            >
              {t('candidate.decision.invite')}
            </Link>
          ) : (
            <RoleNote needs="recruiter" />
          )}
          {leadReserve && (
            <button type="button" className="btn primary" onClick={() => setReserving(true)}>
              {t('candidate.reserve.open')}
            </button>
          )}
          <span id="invite-note" className="visually-hidden">
            {t('candidate.decision.note')}
          </span>
        </div>
        {reserveProblem && (
          <p className="notice bad small cand-problem" role="alert">
            {reserveProblem}
          </p>
        )}
      </header>

      {reserving && (
        <ReserveDialog
          api={api}
          postingId={postingId as string}
          pseudonym={card.pseudonym}
          onClose={() => setReserving(false)}
          onReserved={() => {
            setReserving(false)
            setAnswers((n) => n + 1)
          }}
        />
      )}

      {card.pending_cv && (
        <PendingCv api={api} pseudonym={card.pseudonym} onDecided={() => setAnswers((n) => n + 1)} />
      )}

      {card.dates_apart && (
        <p className="notice bad">
          {card.counts.unknown > 0
            ? t('candidate.apart.notice', { count: number(card.counts.unknown) })
            : t('candidate.apart.noticeNone')}
        </p>
      )}

      <div className="cand-grid">
        <section className="card cand-strip cand-score" aria-labelledby="score-title">
          {/* Each label explains itself in a tip, by the mouse or by Tab: an
              (i) beside each of three short labels crowded the box
              (2026-12-10). */}
          <h2 id="score-title" className="visually-hidden">
            {t('candidate.score.title')}
          </h2>
          <div className="part">
            <span className="part-label" tabIndex={0} data-tip={t('candidate.score.coverageInfo')}>
              {t('candidate.score.coverage')}
            </span>
            <span className="part-value">{number(card.coverage, 2)}</span>
          </div>
          <div className="part">
            <span className="part-label" tabIndex={0} data-tip={
                share === 0
                  ? t('candidate.score.similarityInfoOff')
                  : t('candidate.score.similarityInfo', { share: number(share) })
              }>
              {t('candidate.score.similarity')}
            </span>
            <span className="part-value">{number(card.similarity, 2)}</span>
            {share !== 0 && (
              <span className="part-note">{t('candidate.score.similarityOn', { share: number(share) })}</span>
            )}
          </div>
          <div className="part total">
            <span className="part-label" tabIndex={0} data-tip={t('candidate.score.totalInfo')}>
              {t('candidate.score.total')}
            </span>
            <span className="part-value">{number(card.score, 2)}</span>
          </div>
        </section>
        <InterviewStrip api={api} pseudonym={card.pseudonym} />

        <section className="card cand-pane" aria-labelledby="evidence-title">
          <div className="cand-pane-head">
            <h2 id="evidence-title" className="h2">
              {t('candidate.evidence.title')}
            </h2>
          </div>
          {/* The bar is a shortcut for the mouse; the buttons under it do the
              same for the keyboard and a finger, so the bar stays hidden from
              a screen reader and out of the Tab order. */}
          <div className={`status-bar${showing ? ' picking' : ''}`} aria-hidden="true">
            {present.map((s) =>
              offerFilter ? (
                <button
                  key={s}
                  type="button"
                  tabIndex={-1}
                  className={`status-${s}${showing === s ? ' on' : ''}`}
                  style={{ flexGrow: count(s) }}
                  data-tip={t(`candidate.bar.${s}` as TextKey, { count: number(count(s)) })}
                  onClick={() => toggleStatus(s)}
                />
              ) : (
                <span key={s} className={`status-${s}`} style={{ flexGrow: count(s) }} />
              ),
            )}
          </div>
          {offerFilter ? (
            <div
              className={`status-legend status-filter${showing ? ' picking' : ''}`}
              role="group"
              aria-label={t('candidate.filter.label')}
            >
              {present.map((s) => (
                <button key={s} type="button" aria-pressed={showing === s} onClick={() => toggleStatus(s)}>
                  <i className={`status-${s}`} aria-hidden="true" />
                  {t(`candidate.bar.${s}` as TextKey, { count: number(count(s)) })}
                  {showing === s && <span aria-hidden="true">{'×'}</span>}
                </button>
              ))}
            </div>
          ) : (
            <p className="status-legend">
              {present.map((s) => (
                <span key={s}>
                  <i className={`status-${s}`} aria-hidden="true" />
                  {t(`candidate.bar.${s}` as TextKey, { count: number(count(s)) })}
                </span>
              ))}
            </p>
          )}
          {noneMet && (
            <p className="small none-met">
              {t('candidate.noneMet.lead')}{' '}
              {[
                count('unknown') > 0 && t('candidate.noneMet.unknown', { count: number(count('unknown')) }),
                count('not_met') > 0 && t('candidate.noneMet.notMet', { count: number(count('not_met')) }),
              ]
                .filter(Boolean)
                .join(', ')}
              .
            </p>
          )}
          {warned.length > 0 && (
            <div className="years-strip">
              <span>⚠ {t('candidate.years.strip', { count: number(warned.length) })}</span>
              <button type="button" className="btn ghost compact" onClick={showWarned}>
                {t('candidate.years.show')}
              </button>
            </div>
          )}
          <ul className="evidence scroll-y scroll-evidence" tabIndex={0} aria-labelledby="evidence-title">
            {GROUPS.map((group) => {
              const rows = card.items.flatMap((item, index) =>
                item.importance === group && shownRow(index) ? [index] : [],
              )
              if (rows.length === 0) return null
              return [
                <li key={group} className="evidence-group" aria-hidden="true">
                  {t(`candidate.group.${group}` as TextKey, { count: number(rows.length) })}
                </li>,
                ...rows.map((index) => {
                  const item = card.items[index]
                  const status = statuses[index]
                  const waits = warnedYears(item.note)
                  // A met that only a list of skills shows: the status stays,
                  // the row says where to look (a person changed nothing).
                  const listOnly = item.list_only === true && status === 'met'
                  const others = item.group
                    ? card.items.filter((i) => i !== item && i.group === item.group)
                    : []
                  const covered = others.find((i) => shownStatus(i) === 'met')
                  return (
                    <li
                      key={`${item.skill}-${index}`}
                      id={`requirement-${index}`}
                      className={`evidence-row${index === shownPick ? ' picked' : ''}${waits ? ' waits' : ''}`}
                    >
                      <div className="evidence-top">
                        <button
                          type="button"
                          className="evidence-pick"
                          aria-pressed={index === shownPick}
                          onClick={() => choose(index)}
                        >
                          <span className="strong" translate="no">
                            {item.skill}
                            <span className="visually-hidden">
                              {' '}
                              · {t(`candidate.evidence.${item.importance}` as TextKey)} ·{' '}
                              {t(`candidate.status.${status}` as TextKey)}
                            </span>
                          </span>
                          {status === 'unknown' ? (
                            <span className="muted small">
                              {item.status !== 'unknown'
                                ? t('candidate.evidence.noQuote')
                                : t('candidate.evidence.noInfo')}
                            </span>
                          ) : (
                            <q className="quote mono lines" translate="no">
                              <CvText text={asInCv(content, item.quote)} />
                            </q>
                          )}
                        </button>
                        {/* Beside the button, not in it: the chip takes the
                            focus for its tip. The status is read in the
                            button too. */}
                        <span className="evidence-side">
                          {listOnly && (
                            <TipChip kind="warn" tip={t('candidate.listOnly.note')}>
                              {t('candidate.listOnly.chip')}
                            </TipChip>
                          )}
                          <span className={STATUS_CHIP[status]} aria-hidden="true">
                            {t(`candidate.status.${status}` as TextKey)}
                          </span>
                        </span>
                      </div>
                      {others.length > 0 && (
                        <span className="muted small alt-note">
                          {covered && status !== 'met'
                            ? t('candidate.alt.covered', { skill: covered.skill })
                            : t('candidate.alt.with', { skills: others.map((i) => i.skill).join(', ') })}
                        </span>
                      )}
                      {shownNotes(item.note).map((note, at) => (
                        <span key={at} className={note.warning ? 'judge-warn small' : 'muted small'}>
                          {'key' in note ? t(note.key, note.values) : visible(note.raw)}
                        </span>
                      ))}
                      {waits && (
                        <YearsCheck
                          api={api}
                          postingId={postingId}
                          pseudonym={pseudonym}
                          skill={item.skill}
                          onAnswered={() => setAnswers((n) => n + 1)}
                        />
                      )}
                    </li>
                  )
                }),
              ]
            })}
          </ul>
        </section>

        <section className="card cand-pane" aria-labelledby="cv-title">
          <div className="cand-pane-head stacked">
            <h2 id="cv-title" className="h2">
              {t('candidate.cv.title')}
            </h2>
            <span className="muted small">{t('candidate.cv.hint')}</span>
          </div>
          {nowhere && <p className="small cv-nowhere">{t('candidate.cv.nowhere')}</p>}
          {leftOutNames !== '' && (
            <p className="small muted left-out-note">{t('candidate.leftOut.note', { categories: leftOutNames })}</p>
          )}
          <pre ref={cvBox} className="content cv-text" translate="no">
            {parts.map((part, index) => {
              const text =
                part.marked.length > 0 ? (
                  <mark
                    data-tip={t('candidate.cv.mark')}
                    className={shownPick !== null && part.marked.includes(shownPick) ? 'current' : undefined}
                  >
                    <CvText text={part.text} />
                  </mark>
                ) : (
                  <CvText text={part.text} />
                )
              return part.left ? (
                <span key={index} className="left-out" data-tip={t('candidate.leftOut.tip')}>
                  {text}
                </span>
              ) : (
                <Fragment key={index}>{text}</Fragment>
              )
            })}
          </pre>
        </section>
      </div>

      {askOpen && (
        <AskPanel
          exchanges={exchanges}
          examples={examples(card.items, posting.requirements)}
          pending={pending}
          question={question}
          asking={asking}
          problem={problem}
          onQuestion={setQuestion}
          onAsk={(event) => void ask(event)}
          onClose={() => setAskOpen(false)}
        />
      )}
    </div>
  )
}
