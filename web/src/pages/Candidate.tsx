import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import {
  ApiError,
  type Answer,
  type Api,
  type Card,
  type Posting,
} from '../api/client'
import { InfoTip } from '../components/InfoTip'
import { Waiting } from '../components/Waiting'
import { ScoreRing } from '../components/ScoreRing'
import { visible } from '../lib/visible'
import { useApi } from '../api/context'
import { useI18n } from '../i18n/context'
import { segments } from '../lib/highlight'
import { shownReason } from '../lib/reason'
import { YearsCheck } from '../components/YearsCheck'
import { PendingCv } from '../components/PendingCv'
import { shownNotes, warnedYears } from '../lib/note'
import { shownStatus } from '../lib/status'
import type { TextKey } from '../locales'
import { usePosting } from '../posting/context'
import { shownDetail } from '../lib/detail'

interface Loaded {
  key: string
  card: Card
  posting: Posting
  content: string
}

interface Exchange {
  question: string
  answer: Answer
}

// The large question panel keeps its place for this long while it closes;
// it is the length of the ask-close animation in index.css.
const CLOSE_MS = 200
const REDUCED_MOTION = '(prefers-reduced-motion: reduce)'

const STATUS_CHIP = {
  met: 'chip ok',
  partial: 'chip warn',
  not_met: 'chip bad',
  unknown: 'chip warn',
} as const

function Reason({ reason }: { reason: string | null }) {
  const { t } = useI18n()
  const shown = shownReason(reason)
  if (shown === null) return null
  const text = 'key' in shown ? t(shown.key) : shown.raw
  return <span className="muted small">{t('candidate.answer.why', { reason: text })}</span>
}

export function Candidate({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const { t, number } = useI18n()
  const { postingId } = usePosting()
  const { pseudonym = '' } = useParams()
  // Opened from the list cut to the applicants: the rank on the card is the
  // place in that list.
  const applicantsOnly = useSearchParams()[0].get('scope') === 'applicants'
  const [data, setData] = useState<Loaded | null>(null)
  const [error, setError] = useState<{ key: string; text: string } | null>(null)
  const [question, setQuestion] = useState('')
  const [expanded, setExpanded] = useState(false)
  // The large view stays in the page while its closing animation runs.
  const [closing, setClosing] = useState(false)
  const closeTimer = useRef<number | undefined>(undefined)
  const askInput = useRef<HTMLInputElement | null>(null)
  const open = expanded && !closing

  // Close the large view: with the closing animation, or at once when the
  // person asked for less motion (or the browser cannot tell: a test).
  const collapse = useCallback(() => {
    if (!(typeof window.matchMedia === 'function' && !window.matchMedia(REDUCED_MOTION).matches)) {
      setExpanded(false)
      return
    }
    setClosing(true)
    closeTimer.current = window.setTimeout(() => {
      setExpanded(false)
      setClosing(false)
    }, CLOSE_MS)
  }, [])

  useEffect(() => () => window.clearTimeout(closeTimer.current), [])

  // Escape closes the large view, as it does for any dialog.
  useEffect(() => {
    if (!open) return
    const close = (event: KeyboardEvent) => {
      if (event.key === 'Escape') collapse()
    }
    window.addEventListener('keydown', close)
    askInput.current?.focus()
    return () => window.removeEventListener('keydown', close)
  }, [open, collapse])
  const [asking, setAsking] = useState(false)
  const [asked, setAsked] = useState<{ key: string; list: Exchange[] }>({ key: '', list: [] })
  const [problem, setProblem] = useState<string | null>(null)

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
    <Link className="back" to={applicantsOnly ? '/shortlist?scope=applicants' : '/shortlist'}>
      {t('candidate.back')}
    </Link>
  )
  const failed = error?.key === key ? error : null
  const loaded = data?.key === key ? data : null

  if (failed) {
    return (
      <div className="stack-lg">
        {back}
        <p className="notice bad" role="alert">
          {failed.text}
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

  // The quotes to mark in the CV: those of the findings, then those of the
  // answers given on this screen.
  const quotes = [
    ...card.items.filter((i) => shownStatus(i) !== 'unknown').map((i) => i.quote),
    ...exchanges.filter((e) => e.answer.evidence !== '').map((e) => e.answer.evidence),
  ]
  const parts = segments(content, quotes)

  async function ask(event: FormEvent) {
    event.preventDefault()
    const text = question.trim()
    if (text === '') {
      setProblem(t('candidate.ask.empty'))
      return
    }
    setProblem(null)
    setAsking(true)
    try {
      const answer = await api.askQuestion(postingId as string, pseudonym, text)
      setAsked((previous) => ({
        key,
        list: [...(previous.key === key ? previous.list : []), { question: text, answer }],
      }))
      setQuestion('')
    } catch (failure) {
      setProblem(
        failure instanceof ApiError && failure.unreachable
          ? t('common.error.network')
          : t('common.error.server', {
              detail: shownDetail(failure instanceof Error ? failure.message : String(failure), t),
            }),
      )
    } finally {
      setAsking(false)
    }
  }

  const share = Math.round(posting.weights.similarity * 100)

  return (
    <div className="stack-lg">
      {back}

      <div className="row wide">
        <ScoreRing score={card.score} size="large" />
        <div className="stack">
          <h1 className="h1 mono">{card.pseudonym}</h1>
          <div className="row">
            <span className="chip neutral">{t('candidate.blind')}</span>
            <span className="chip ok">
              {t('candidate.rank', { rank: number(card.rank), total: number(card.pool_size) })}
            </span>
            {card.dates_apart && <span className="chip warn">{t('candidate.apart.chip')}</span>}
            {card.pending_cv && <span className="chip warn">{t('candidate.pending.chip')}</span>}
          </div>
        </div>
      </div>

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

      <div className="split">
        <div className="grow stack-lg">
          <section className="card stack" aria-labelledby="score-title">
            <h2 id="score-title" className="h2">
              {t('candidate.score.title')}
            </h2>
            <div className="tiles">
              <div className="part">
                <span className="part-label">
                  {t('candidate.score.coverage')}
                  <InfoTip label={t('candidate.score.coverage')}>
                    {t('candidate.score.coverageInfo')}
                  </InfoTip>
                </span>
                <span className="part-value">{number(card.coverage, 2)}</span>
                <span className="bar-track">
                  <span className="bar-fill" style={{ width: `${card.coverage * 100}%` }} />
                </span>
              </div>
              <div className="part">
                <span className="part-label">
                  {t('candidate.score.similarity')}
                  <InfoTip label={t('candidate.score.similarity')}>
                    {t('candidate.score.similarityInfo')}
                  </InfoTip>
                </span>
                <span className="part-value">{number(card.similarity, 2)}</span>
                <span className="bar-track">
                  <span className="bar-fill" style={{ width: `${card.similarity * 100}%` }} />
                </span>
                {share !== 0 && (
                  <span className="part-note">
                    {t('candidate.score.similarityOn', { share: number(share) })}
                  </span>
                )}
              </div>
              <div className="part total">
                <span className="part-label">
                  {t('candidate.score.total')}
                  <InfoTip label={t('candidate.score.total')}>
                    {t('candidate.score.totalInfo')}
                  </InfoTip>
                </span>
                <span className="part-value">{number(card.score, 2)}</span>
              </div>
            </div>
          </section>

          <section className="card stack" aria-labelledby="evidence-title">
            <h2 id="evidence-title" className="h2">
              {t('candidate.evidence.title')}
            </h2>
            <ul
              className="evidence scroll-y scroll-evidence"
              tabIndex={0}
              aria-labelledby="evidence-title"
            >
              {card.items.map((item) => {
                const status = shownStatus(item)
                return (
                  <li key={item.skill} className="evidence-row">
                    <span className="strong" translate="no">
                      {item.skill}{' '}
                      <span className="muted weak">
                        · {t(`candidate.evidence.${item.importance}` as TextKey)}
                      </span>
                    </span>
                    <span className={STATUS_CHIP[status]}>
                      {t(`candidate.status.${status}` as TextKey)}
                    </span>
                    <span className="evidence-text">
                      {status === 'unknown' ? (
                        <span className="muted small">
                          {item.status !== 'unknown'
                            ? t('candidate.evidence.noQuote')
                            : t('candidate.evidence.noInfo')}
                        </span>
                      ) : (
                        <q className="quote mono" translate="no">
                          {visible(item.quote)}
                        </q>
                      )}
                      {shownNotes(item.note).map((note, index) => (
                        <span key={index} className={note.warning ? 'judge-warn small' : 'muted small'}>
                          {'key' in note ? t(note.key, note.values) : visible(note.raw)}
                        </span>
                      ))}
                      {warnedYears(item.note) && (
                        <YearsCheck
                          api={api}
                          postingId={postingId}
                          pseudonym={pseudonym}
                          skill={item.skill}
                          onAnswered={() => setAnswers((count) => count + 1)}
                        />
                      )}
                    </span>
                  </li>
                )
              })}
            </ul>
          </section>

          <section className="card stack" aria-labelledby="cv-title">
            <h2 id="cv-title" className="h2">
              {t('candidate.cv.title')}
            </h2>
            <p className="muted small">{t('candidate.cv.hint')}</p>
            <pre className="content" translate="no">
              {parts.map((part, index) =>
                part.marked.length > 0 ? (
                  <mark key={index} title={t('candidate.cv.mark')}>
                    {visible(part.text)}
                  </mark>
                ) : (
                  visible(part.text)
                ),
              )}
            </pre>
          </section>
        </div>

        <div className="side stack-lg">
          {expanded && <div className={closing ? 'backdrop closing' : 'backdrop'} onClick={collapse} />}
          <section
            className={
              closing ? 'card stack ask-panel expanded closing' : expanded ? 'card stack ask-panel expanded' : 'card stack ask-panel'
            }
            aria-labelledby="ask-title"
          >
            <div className="ask-head">
              <div className="stack tight">
                <h2 id="ask-title" className="h2">
                  {t('candidate.ask.title')}
                </h2>
                <span className="muted small">{t('candidate.ask.hint')}</span>
              </div>
              <button
                type="button"
                className="icon-btn small"
                aria-expanded={open}
                aria-label={open ? t('candidate.ask.collapse') : t('candidate.ask.expand')}
                title={open ? t('candidate.ask.collapse') : t('candidate.ask.expand')}
                onClick={() => (open ? collapse() : setExpanded(true))}
              >
                <svg
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  {open ? (
                    <path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7" />
                  ) : (
                    <path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7" />
                  )}
                </svg>
              </button>
            </div>
            <div className="chat-scroll">
              <ol className="chat" aria-live="polite">
              {exchanges.map((exchange, index) => (
                <li key={index} className="stack tight">
                  <div className="bubble you">
                    <span className="visually-hidden">{t('candidate.ask.you')}: </span>
                    {exchange.question}
                  </div>
                  <div className="bubble agent">
                    <span className="visually-hidden">{t('candidate.ask.agent')}: </span>
                    {t(`candidate.answer.${exchange.answer.answer}` as TextKey)}
                    {exchange.answer.evidence !== '' && (
                      <q className="quote mono" translate="no">
                        {visible(exchange.answer.evidence)}
                      </q>
                    )}
                    <Reason reason={exchange.answer.reason} />
                  </div>
                </li>
              ))}
              </ol>
            </div>
            <form className="add" onSubmit={(event) => void ask(event)}>
              <label className="visually-hidden" htmlFor="ask-input">
                {t('candidate.ask.label')}
              </label>
              <input
                id="ask-input"
                ref={askInput}
                type="text"
                value={question}
                placeholder={t('candidate.ask.placeholder')}
                maxLength={300}
                disabled={asking}
                onChange={(event) => setQuestion(event.target.value)}
              />
              <button type="submit" className="btn primary compact" disabled={asking}>
                {asking ? t('candidate.ask.busy') : t('candidate.ask.submit')}
              </button>
            </form>
            <div role="status" aria-live="polite">
              {problem && <p className="notice bad">{problem}</p>}
            </div>
          </section>

          <section className="card stack" aria-labelledby="decision-title">
            <h2 id="decision-title" className="h2">
              {t('candidate.decision.title')}
            </h2>
            <Link
              className="btn primary"
              to={`/approvals?candidate=${encodeURIComponent(card.pseudonym)}`}
            >
              {t('candidate.decision.invite')}
            </Link>
            <span className="muted small">{t('candidate.decision.note')}</span>
          </section>
        </div>
      </div>
    </div>
  )
}
