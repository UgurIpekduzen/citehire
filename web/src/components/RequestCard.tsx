// One request of the approval queue, as the detail pane shows it: the kind,
// the time and place, the e-mail as it will be sent, for a change that waits
// the steps of its interview so far, whether the interview was cancelled
// since, and the decision. The candidate's
// identity is never here: the box says only whether it was opened. A long
// letter shows its first lines and opens whole in a window (LetterDialog);
// the buttons stay at the bottom of the pane.
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import type { Api, Approval, Preview } from '../api/client'
import { useI18n } from '../i18n/context'
import { actorName } from '../lib/actor'
import { eventText, type ApprovalEvent } from '../lib/events'
import { stateOf } from '../lib/queue'
import { INTERVIEW_KINDS } from '../lib/interviewKinds'
import type { TextKey } from '../locales'
import { LetterDialog } from './LetterDialog'
import { PlaceLine } from './PlaceLine'
import { TipChip } from './TipChip'

const CHIP = {
  pending: 'chip warn',
  approved: 'chip warn',
  sent: 'chip ok',
  rejected: 'chip bad',
  edited: 'chip neutral',
} as const

export function RequestCard({
  api,
  approval,
  decides,
  busy,
  flash,
  steps,
  cancelledAt,
  keepDays,
  onApprove,
  onReject,
  onSend,
  onEdit,
  onOpenRequest,
  onBack,
}: {
  api: Api
  approval: Approval
  // The tab works as the hiring manager, who decides and sends.
  decides: boolean
  busy: boolean
  // Lit for a moment after a finding of the record audit led here.
  flash: boolean
  // Every step of the interview this request belongs to, oldest first.
  steps: readonly ApprovalEvent[]
  // When the cancellation of this interview was sent; null: not cancelled.
  cancelledAt: string | null
  // How many days the records of a cancelled interview stay in the list
  // (the server's rule).
  keepDays: number
  onApprove: () => void
  onReject: () => void
  onSend: () => void
  // Opens the window that changes an invitation still waiting; given only
  // to the recruiter, who asked for it.
  onEdit?: () => void
  // Opens another request of the queue: the one an edit put in this one's
  // place.
  onOpenRequest: (id: number) => void
  // Back to the list, on a phone where the list and the request are not
  // side by side.
  onBack: () => void
}) {
  const { t, lang, number } = useI18n()
  const [preview, setPreview] = useState<Preview | null | 'failed'>(null)
  // The letter is longer than the lines the box shows: cut, with a way to
  // the whole text.
  const [long, setLong] = useState(false)
  const [letterOpen, setLetterOpen] = useState(false)
  const letter = useRef<HTMLParagraphElement | null>(null)
  const state = stateOf(approval)
  // Closed by an edit, not by a decision: the number of the new request.
  const edited = approval.replaced_by ?? null
  const body = preview !== null && preview !== 'failed' ? preview.body : null

  // Measured with the cut put on for a moment: the room the pane leaves the
  // letter against the text's height. React puts it back for a long letter.
  // It is measured again when that room changes (the window, the parts
  // above), as the lines rewrap or the box grows or shrinks.
  useLayoutEffect(() => {
    const element = letter.current
    if (element === null) return
    const measure = () => {
      const had = element.classList.contains('clipped')
      element.classList.add('clipped')
      const cut = element.scrollHeight > element.clientHeight + 1
      if (!had) element.classList.remove('clipped')
      setLong(cut)
    }
    measure()
    window.addEventListener('resize', measure)
    // A browser tells when the box changes size; the test page has no such
    // observer and measures on a resize only.
    const watch = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure)
    watch?.observe(element)
    return () => {
      window.removeEventListener('resize', measure)
      watch?.disconnect()
    }
  }, [body])

  // The page gives each request a card of its own (a key), so the preview
  // of the one before is never shown here.
  useEffect(() => {
    let current = true
    api
      .readPreview(approval.id)
      .then((shown) => current && setPreview(shown))
      .catch(() => current && setPreview('failed'))
    return () => {
      current = false
    }
  }, [api, approval.id])

  const start = new Date(approval.starts_at)
  const end = new Date(start.getTime() + approval.minutes * 60_000)
  // The day only: the hours come right after it as a range, and a start time
  // here would show the start twice.
  const day = new Intl.DateTimeFormat(lang, { weekday: 'long', day: 'numeric', month: 'long' })
  const clock = new Intl.DateTimeFormat(lang, { hour: '2-digit', hourCycle: 'h23', minute: '2-digit' })
  const stamp = new Intl.DateTimeFormat(lang, { dateStyle: 'short', timeStyle: 'short', hourCycle: 'h23' })
  const reason = INTERVIEW_KINDS.find(([code]) => code === approval.reason)
  // A letter already sent is no preview any more.
  const letterTitle =
    approval.action === 'invitation'
      ? state === 'sent'
        ? 'approvals.preview.titleSent'
        : 'approvals.preview.title'
      : state === 'sent'
        ? 'approvals.preview.titleChangeSent'
        : 'approvals.preview.titleChange'

  return (
    <article
      id={`request-${approval.id}`}
      tabIndex={-1}
      className={flash ? 'stack request flash' : 'stack request'}
      aria-label={approval.pseudonym}
    >
      <button type="button" className="link back-to-list" onClick={onBack}>
        {t('approvals.list.back')}
      </button>
      <div className="row">
        <span className="mono big">{approval.pseudonym}</span>
        {edited ? (
          <span className="chip neutral">{t('approvals.edit.state')}</span>
        ) : (
          // Why a waiting request has no decision here, said on its state:
          // a line under the buttons took room for it (2026-12-10).
          !decides && (state === 'pending' || state === 'approved') ? (
            <TipChip kind="warn" tip={t('common.role.only.manager')}>
              {t(`approvals.state.${state}` as TextKey)}
            </TipChip>
          ) : (
            <span className={CHIP[state]}>{t(`approvals.state.${state}` as TextKey)}</span>
          )
        )}
        {reason && <span className="chip neutral">{t(`approvals.reason.${reason[1]}` as TextKey)}</span>}
        {approval.action === 'reschedule' && <span className="chip neutral">{t('approvals.kind.reschedule')}</span>}
        {approval.action === 'cancel' && <span className="chip neutral">{t('approvals.kind.cancel')}</span>}
        <span className="push-right muted small">
          {t('approvals.list.asked', {
            who: actorName(t, approval.requested_by),
            when: stamp.format(new Date(approval.requested_at)),
          })}
        </span>
      </div>

      {cancelledAt !== null && (
        <p className="notice bad">
          {t('approvals.cancelledOn', {
            when: stamp.format(new Date(cancelledAt)),
            days: number(keepDays),
          })}
        </p>
      )}

      <div className="pair">
        <div className="box locked-box">
          <span className="box-label">{t('approvals.identity.title')}</span>
          <span className="box-text">
            {t(
              edited
                ? 'approvals.edit.identity'
                : state === 'sent'
                  ? 'approvals.identity.sent'
                  : state === 'rejected'
                    ? 'approvals.identity.rejected'
                    : 'approvals.identity.pending',
            )}
          </span>
        </div>
        <div className="box">
          <span className="box-label">
            {t(
              approval.action === 'cancel'
                ? 'approvals.time.titleCancel'
                : approval.action === 'reschedule'
                  ? 'approvals.time.titleChange'
                  : state === 'sent'
                    ? 'approvals.time.titleSent'
                    : 'approvals.time.title',
            )}
          </span>
          <span className="box-text strong">
            {day.format(start)}
            {' · '}
            {t('approvals.time.value', { from: clock.format(start), to: clock.format(end) })}
          </span>
          {/* A cancel carries no place: the meeting is not taking place. */}
          {approval.action !== 'cancel' && <PlaceLine place={approval.location} ownServer={approval.own_server} />}
          <span className="muted small">{t('approvals.time.length', { minutes: number(approval.minutes) })}</span>
          {/* The time, length and place are what an edit changes: the
              button stands with them. */}
          {onEdit && approval.action === 'invitation' && state === 'pending' && (
            <button type="button" className="btn ghost small" disabled={busy} onClick={onEdit}>
              {t('approvals.edit.button')}
            </button>
          )}
        </div>
      </div>

      {/* Only a change to a sent invitation (a reschedule or a cancel) that
          still waits has a history worth seeing before the decision: when
          the invitation went out and how often it moved. Closed, so the
          letter stays in sight; the rest is in the steps of the queue. */}
      {approval.action !== 'invitation' &&
        (state === 'pending' || state === 'approved') &&
        steps.length > 1 && (
        <details className="box steps-box">
          <summary className="box-label">
            {t('approvals.steps.title', { count: number(steps.length) })}
          </summary>
          <ol className="request-steps">
            {steps.map((event) => (
              <li key={`${event.a.id}-${event.kind}`}>
                <span className="mono muted small">{stamp.format(new Date(event.at))}</span>{' '}
                {eventText(t, event)}
              </li>
            ))}
          </ol>
        </details>
      )}

      <div className="box letter-box">
        <span className="box-label">
          {t(letterTitle)}
        </span>
        {preview === null ? (
          <span className="muted small">{t('approvals.preview.loading')}</span>
        ) : preview === 'failed' ? (
          <span className="muted small">{t('approvals.preview.failed')}</span>
        ) : (
          <>
            <strong className="box-text">
              {t('approvals.preview.subject', { subject: preview.subject })}
            </strong>
            <p
              ref={letter}
              className={long ? 'letter clipped' : 'letter'}
              lang={approval.language}
              onClick={long ? () => setLetterOpen(true) : undefined}
            >
              {preview.body}
            </p>
            <div className="row">
              <span className="chip neutral">{preview.attachment}</span>
              {long && (
                <button type="button" className="btn ghost small" onClick={() => setLetterOpen(true)}>
                  {t('approvals.preview.more')}
                </button>
              )}
            </div>
            {letterOpen && (
              <LetterDialog
                title={t(letterTitle)}
                subject={t('approvals.preview.subject', { subject: preview.subject })}
                body={preview.body}
                attachment={preview.attachment}
                language={approval.language}
                onClose={() => setLetterOpen(false)}
              />
            )}
          </>
        )}
      </div>

      <div className="request-actions stack tight">
        <div className="row">
          {decides && state === 'pending' && (
            <>
              <button type="button" className="btn primary" disabled={busy} onClick={onApprove}>
                {busy ? t('approvals.approve.busy') : t('approvals.approve')}
              </button>
              <button type="button" className="btn danger" disabled={busy} onClick={onReject}>
                {t('approvals.reject')}
              </button>
            </>
          )}
          {edited && (
            <button type="button" className="btn ghost" onClick={() => onOpenRequest(edited)}>
              {t('approvals.edit.open')}
            </button>
          )}
          {decides && state === 'approved' && (
            <button type="button" className="btn primary" disabled={busy} onClick={onSend}>
              {busy ? t('approvals.approve.busy') : t('approvals.resend')}
            </button>
          )}
          <Link
            className="btn ghost"
            to={`/candidate/${encodeURIComponent(approval.pseudonym)}`}
            aria-label={t('approvals.card.open', { pseudonym: approval.pseudonym })}
          >
            {t('approvals.card.link')}
          </Link>
          {/* The name is not shown here: the queue decides blind. A sent
              invitation leads to its meeting, where the name is shown and
              written down (the interviews screen). */}
          {approval.action === 'invitation' && state === 'sent' && cancelledAt === null && (
            <Link
              className="btn ghost"
              to={`/interviews?open=${approval.id}`}
              data-tip={t('approvals.interviews.tip')}
            >
              {t('approvals.interviews.link')}
            </Link>
          )}
        </div>
      </div>
    </article>
  )
}
