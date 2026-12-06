// One request of the approval queue, as the detail pane shows it: the kind,
// the time and place, the e-mail as it will be sent, for a change that waits
// the steps of its interview so far, whether the interview was cancelled
// since, and the decision. The candidate's
// identity is never here: the box says only whether it was opened. The buttons
// stay at the bottom of the pane however long the letter is.
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type { Api, Approval, Preview } from '../api/client'
import { useI18n } from '../i18n/context'
import { eventText, type ApprovalEvent } from '../lib/events'
import { stateOf } from '../lib/queue'
import { INTERVIEW_KINDS } from '../lib/interviewKinds'
import type { TextKey } from '../locales'
import { PlaceLine } from './PlaceLine'

const CHIP = {
  pending: 'chip warn',
  approved: 'chip warn',
  sent: 'chip ok',
  rejected: 'chip bad',
} as const

export function RequestCard({
  api,
  approval,
  approver,
  busy,
  flash,
  steps,
  cancelledAt,
  keepDays,
  onApprove,
  onReject,
  onSend,
  onBack,
}: {
  api: Api
  approval: Approval
  approver: string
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
  // Back to the list, on a phone where the list and the request are not
  // side by side.
  onBack: () => void
}) {
  const { t, lang, number } = useI18n()
  const [preview, setPreview] = useState<Preview | null | 'failed'>(null)
  const state = stateOf(approval)
  // The one who asked does not decide (the server refuses it too).
  const own =
    approver.trim() !== '' &&
    approval.requested_by.trim().toLocaleLowerCase() === approver.trim().toLocaleLowerCase()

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
        <span className={CHIP[state]}>{t(`approvals.state.${state}` as TextKey)}</span>
        {reason && <span className="chip neutral">{t(`approvals.reason.${reason[1]}` as TextKey)}</span>}
        {approval.action === 'reschedule' && <span className="chip neutral">{t('approvals.kind.reschedule')}</span>}
        {approval.action === 'cancel' && <span className="chip neutral">{t('approvals.kind.cancel')}</span>}
        <span className="push-right muted small">
          {t('approvals.list.asked', {
            who: approval.requested_by,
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
              state === 'sent'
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
          <span className="muted small">{t('approvals.new.minutes')}: {number(approval.minutes)}</span>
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

      <div className="box">
        <span className="box-label">
          {t(approval.action === 'invitation' ? 'approvals.preview.title' : 'approvals.preview.titleChange')}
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
            <p className="letter" lang={approval.language}>
              {preview.body}
            </p>
            <span className="chip neutral self-start">{preview.attachment}</span>
          </>
        )}
      </div>

      <div className="request-actions stack tight">
        <div className="row">
          {state === 'pending' && (
            <>
              <button type="button" className="btn primary" disabled={busy || own} onClick={onApprove}>
                {busy ? t('approvals.approve.busy') : t('approvals.approve')}
              </button>
              <button type="button" className="btn danger" disabled={busy || own} onClick={onReject}>
                {t('approvals.reject')}
              </button>
            </>
          )}
          {state === 'approved' && (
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
        </div>
        {state === 'pending' && approver.trim() === '' && (
          <span className="muted small">{t('approvals.noName')}</span>
        )}
        {state === 'pending' && own && <span className="muted small">{t('approvals.own')}</span>}
      </div>
    </article>
  )
}
