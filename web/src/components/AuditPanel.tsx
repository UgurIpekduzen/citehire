// The audit log of the approval screen, in a side panel: every step of
// every request (asked, decided, sent), newest first, with the check of the
// records under it. A line is a button that closes the panel and goes to
// its request's card; a box keeps the lines of one candidate code. The
// lines hold no identity value: a code, a time and the name of a person of
// the team.
import { useId, useState } from 'react'
import type { AuditSummary } from '../api/client'
import { useI18n } from '../i18n/context'
import type { ApprovalEvent } from '../lib/events'
import type { TextKey } from '../locales'
import { Modal } from './Modal'

// The line of the log for an event: a change to a sent invitation (a
// reschedule or a cancel) names its kind; the decisions read the same.
function auditKey(action: string, kind: ApprovalEvent['kind']): TextKey {
  if (action !== 'invitation') {
    if (kind === 'requested') return 'approvals.audit.requestedChange'
    if (kind === 'sent') return 'approvals.audit.sentChange'
  }
  return `approvals.audit.${kind}` as TextKey
}

export function AuditPanel({
  events,
  audit,
  sentCount,
  onPick,
  onClose,
}: {
  events: readonly ApprovalEvent[]
  audit: AuditSummary | null
  sentCount: number
  // Go to the card of this request.
  onPick: (id: number) => void
  onClose: () => void
}) {
  const { t, lang, number } = useI18n()
  const titleId = useId()
  const [query, setQuery] = useState('')
  const wanted = query.trim().toUpperCase()
  const shown =
    wanted === '' ? events : events.filter((event) => event.a.pseudonym.toUpperCase().includes(wanted))
  const when = new Intl.DateTimeFormat(lang, { dateStyle: 'short', timeStyle: 'short' })

  return (
    <Modal labelledBy={titleId} onClose={onClose} variant="side">
      <div className="row between">
        <h2 id={titleId} className="h2">
          {t('approvals.audit.title')}
        </h2>
        <button
          type="button"
          className="icon-btn small"
          data-autofocus
          aria-label={t('pool.dialog.close')}
          title={t('pool.dialog.close')}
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
      <div className="stack tight">
        <strong>{t('approvals.audit.sentCount', { count: sentCount })}</strong>
        {audit && (
          <span className={audit.violations === 0 ? 'small' : 'notice bad small'}>
            {audit.violations === 0
              ? t('approvals.audit.check.ok', {
                  requests: audit.requests,
                  openings: audit.openings,
                })
              : t('approvals.audit.check.bad', {
                  violations: audit.violations,
                  unapproved: audit.unapproved,
                })}
          </span>
        )}
        <span className="muted small">{t('approvals.audit.note')}</span>
      </div>
      {events.length === 0 ? (
        <p className="muted small">{t('approvals.audit.none')}</p>
      ) : (
        <>
          <div className="row">
            <input
              type="search"
              className="text-input pool-search"
              aria-label={t('approvals.audit.search')}
              placeholder={t('approvals.audit.placeholder')}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
            <span className="muted small push-right" aria-live="polite">
              {wanted === ''
                ? t('approvals.audit.count', { count: number(events.length) })
                : t('approvals.audit.found', {
                    count: number(shown.length),
                    total: number(events.length),
                  })}
            </span>
          </div>
          <p className="muted small">{t('approvals.audit.hint')}</p>
          {shown.length === 0 ? (
            <p className="muted small">{t('approvals.audit.noMatch')}</p>
          ) : (
            <ol className="steps audit-list" aria-label={t('approvals.audit.title')}>
              {shown.map((event) => (
                <li key={`${event.a.id}-${event.kind}`}>
                  <button
                    type="button"
                    className="audit-line"
                    title={t('approvals.audit.goTo', { pseudonym: event.a.pseudonym })}
                    onClick={() => onPick(event.a.id)}
                  >
                    <span className="mono muted">{when.format(new Date(event.at))}</span>
                    {' · '}
                    {t(auditKey(event.a.action, event.kind), {
                      pseudonym: event.a.pseudonym,
                      who: event.a.decided_by ?? '',
                      kind: t(
                        event.a.action === 'cancel'
                          ? 'approvals.audit.kind.cancel'
                          : 'approvals.audit.kind.reschedule',
                      ),
                    })}
                  </button>
                </li>
              ))}
            </ol>
          )}
        </>
      )}
    </Modal>
  )
}
