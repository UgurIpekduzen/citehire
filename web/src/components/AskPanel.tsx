// The questions about one candidate, in a panel from the right edge of the
// card. Only this candidate's CV is used and every answer comes with a quote
// from it; the card keeps the exchanges, so they are there again when the
// panel opens a second time, and their quotes are marked in the CV behind.
import { useId, type FormEvent } from 'react'
import type { Answer } from '../api/client'
import { useI18n } from '../i18n/context'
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
  question,
  asking,
  problem,
  onQuestion,
  onAsk,
  onClose,
}: {
  exchanges: readonly Exchange[]
  question: string
  asking: boolean
  problem: string | null
  onQuestion: (text: string) => void
  onAsk: (event: FormEvent) => void
  onClose: () => void
}) {
  const { t } = useI18n()
  const titleId = useId()
  return (
    <Modal labelledBy={titleId} onClose={onClose} variant="side">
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
