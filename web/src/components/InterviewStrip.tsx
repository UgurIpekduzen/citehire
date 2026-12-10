// The interviews strip of the candidate card: an invitation that waits, or
// the latest one sent and what became of it, with a way to its request in
// the approval queue. It reads the queue itself, so a card is not held back
// while it loads, and a failure here leaves the rest of the card as it is.
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type { Api } from '../api/client'
import { useI18n } from '../i18n/context'
import { INTERVIEW_KINDS } from '../lib/interviewKinds'
import { lastInterview, type InterviewLine } from '../lib/lastInterview'
import type { TextKey } from '../locales'

const STATE_CHIP = {
  scheduled: 'chip ok',
  cancelled: 'chip bad',
  change: 'chip warn',
} as const

export function InterviewStrip({ api, pseudonym }: { api: Api; pseudonym: string }) {
  const { t, lang, number } = useI18n()
  const [line, setLine] = useState<{ pseudonym: string; line: InterviewLine | 'failed' } | null>(null)

  useEffect(() => {
    let current = true
    Promise.all([api.listInterviews(), api.listApprovals()])
      .then(([interviews, approvals]) => {
        if (current) setLine({ pseudonym, line: lastInterview(interviews, approvals, pseudonym) })
      })
      .catch(() => current && setLine({ pseudonym, line: 'failed' }))
    return () => {
      current = false
    }
  }, [api, pseudonym])

  const shown = line?.pseudonym === pseudonym ? line.line : null
  const when = new Intl.DateTimeFormat(lang, {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    hourCycle: 'h23',
    minute: '2-digit',
  })

  function kindOf(reason: string): string | null {
    const found = INTERVIEW_KINDS.find(([code]) => code === reason)
    return found ? t(`approvals.reason.${found[1]}` as TextKey) : null
  }

  let body
  let request: number | null = null
  if (shown === null) {
    body = <span className="muted">…</span>
  } else if (shown === 'failed') {
    body = <span className="muted">{t('candidate.interviews.failed')}</span>
  } else if (shown.kind === 'none') {
    body = <span className="muted">{t('candidate.interviews.none')}</span>
  } else {
    const item = shown.kind === 'waiting' ? shown.request : shown.interview
    request = shown.kind === 'waiting' ? shown.request.id : shown.request
    const kind = kindOf(item.reason)
    body = (
      <>
        <span>
          {kind ? `${kind} · ` : ''}
          {when.format(new Date(item.starts_at))}
        </span>
        {shown.kind === 'waiting' ? (
          <span className="chip warn">{t('candidate.interviews.waiting')}</span>
        ) : (
          <span className={STATE_CHIP[shown.state]}>{t(`candidate.interviews.${shown.state}` as TextKey)}</span>
        )}
        {shown.earlier > 0 && (
          <span className="muted small">{t('candidate.interviews.more', { count: number(shown.earlier) })}</span>
        )}
      </>
    )
  }

  return (
    <section className="card cand-strip" aria-labelledby="interviews-title">
      <h2 id="interviews-title" className="strip-label">
        {t('candidate.interviews.title')}
      </h2>
      <div className="strip-body">{body}</div>
      {request !== null && (
        <Link className="strip-go push-right" to={`/approvals?request=${request}`}>
          {t('candidate.interviews.open')} <span aria-hidden="true">→</span>
        </Link>
      )}
    </section>
  )
}
