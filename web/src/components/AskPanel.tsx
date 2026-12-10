// The questions about one candidate, in a window over the middle of the
// card: wide enough for a row of example questions above the talk. Only this candidate's CV is used and every answer comes with a quote
// from it; the card keeps the exchanges, so they are there again when the
// panel opens a second time, and their quotes are marked in the CV behind.
import { useId, type FormEvent } from 'react'
import type { Answer } from '../api/client'
import { useI18n } from '../i18n/context'
import type { Example } from '../lib/examples'
import { shownReason } from '../lib/reason'
import type { TextKey } from '../locales'
import { Modal } from './Modal'
import { Coded } from './Coded'
import { CvText } from './CvText'

export interface Exchange {
  question: string
  answer: Answer
}

function Reason({ reason }: { reason: string | null }) {
  const { t } = useI18n()
  const shown = shownReason(reason)
  if (shown === null) return null
  const text = 'key' in shown ? t(shown.key) : shown.raw
  return <span className="muted small">{t('candidate.answer.why', { reason: text })}</span>
}

export function AskPanel({
  exchanges,
  examples,
  pending,
  question,
  asking,
  problem,
  onQuestion,
  onAsk,
  onClose,
}: {
  exchanges: readonly Exchange[]
  examples: readonly Example[]
  // The question on its way to the model, shown at once with a sign that
  // the answer is being written; null when nothing is asked.
  pending: string | null
  question: string
  asking: boolean
  problem: string | null
  onQuestion: (text: string) => void
  onAsk: (event: FormEvent) => void
  onClose: () => void
}) {
  const { t } = useI18n()
  const titleId = useId()
  const hintId = useId()
  const asked = new Set(exchanges.map((exchange) => exchange.question))
  const shown = examples
    .map((example) =>
      example.kind === 'fixed'
        ? t(`candidate.ask.example.fixed${example.index}` as TextKey)
        : example.kind === 'years'
          ? t('candidate.ask.example.years', { skill: example.skill, years: example.years })
          : t('candidate.ask.example.skill', { skill: example.skill }),
    )
    .filter((text) => !asked.has(text) && text !== pending)
  // A click only writes the question: the person may change it, and nothing
  // is asked before they send it.
  function pick(text: string) {
    onQuestion(text)
    document.getElementById('ask-input')?.focus()
  }
  return (
    <Modal labelledBy={titleId} onClose={onClose} variant="wide" className="ask-dialog">
      <div className="ask-head">
        <div className="stack tight">
          <h2 id={titleId} className="h2">
            {t('candidate.ask.title')}
          </h2>
          <span className="muted small">{t('candidate.ask.hint')}</span>
        </div>
        <button
          type="button"
          className="icon-btn small"
          aria-label={t('candidate.ask.close')}
          data-tip={t('candidate.ask.close')}
          onClick={onClose}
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
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </div>
      {shown.length > 0 && (
        <div className="ask-examples" role="group" aria-label={t('candidate.ask.examples')} aria-describedby={hintId}>
          <span className="muted small" id={hintId}>
            {t('candidate.ask.examples')} · {t('candidate.ask.examples.hint')}
          </span>
          {shown.map((text) => (
            <button
              key={text}
              type="button"
              className="btn ghost small ask-example"
              disabled={asking}
              onClick={() => pick(text)}
            >
              {text}
            </button>
          ))}
        </div>
      )}
      <div className="chat-scroll ask-chat">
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
                    <CvText text={exchange.answer.evidence} />
                  </q>
                )}
                <Reason reason={exchange.answer.reason} />
              </div>
            </li>
          ))}
          {pending !== null && (
            <li className="stack tight">
              <div className="bubble you">
                <span className="visually-hidden">{t('candidate.ask.you')}: </span>
                {pending}
              </div>
              <div className="bubble agent thinking" role="status">
                <span>{t('candidate.ask.thinking')}</span>
                <span className="thinking-dots" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </span>
              </div>
            </li>
          )}
        </ol>
      </div>
      <form className="add" onSubmit={onAsk}>
        <label className="visually-hidden" htmlFor="ask-input">
          {t('candidate.ask.label')}
        </label>
        <input
          id="ask-input"
          data-autofocus
          type="text"
          value={question}
          placeholder={t('candidate.ask.placeholder')}
          maxLength={300}
          disabled={asking}
          onChange={(event) => onQuestion(event.target.value)}
        />
        <button type="submit" className="btn primary compact" disabled={asking}>
          {asking ? t('candidate.ask.busy') : t('candidate.ask.submit')}
        </button>
      </form>
      <div role="status" aria-live="polite">
        {problem && (
          <p className="notice bad">
            <Coded text={problem} />
          </p>
        )}
      </div>
    </Modal>
  )
}
