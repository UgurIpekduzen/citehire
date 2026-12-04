// The findings of the record check of the approvals (`GET /approvals/audit`),
// each with the candidate's code and a way to its request. A person reads
// them in the application, not in a terminal (2026-12-04). They stand where
// they are acted on: a band on the approval page and the identity store's
// card on the System page; a side panel of every step was tried and taken
// out the same day, as it repeated the queue. Nothing here holds an
// identity value: a code, a kind of finding and a request number.
import type { AuditFinding } from '../api/client'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { sortedFindings } from '../lib/findings'

// The codes the audit writes (`src/approval/audit.py`) that have a
// sentence; another one is shown as the audit wrote it, in English.
const KNOWN = new Set([
  'run-not-approved',
  'opened-not-approved',
  'opening-without-request',
  'opening-unknown-request',
  'opened-other-candidate',
  'opened-under-other-approver',
  'approved-without-approver',
  'approved-without-time',
  'times-out-of-order',
  'carried-out-without-opening',
  'stuck',
  'refusal-burst',
])

// One finding: its kind, its sentence, the candidate's code and a way to
// its request when it has one.
function FindingLine({ finding, onPick }: { finding: AuditFinding; onPick: (id: number) => void }) {
  const { t } = useI18n()
  const known = KNOWN.has(finding.code)
  const text = (
    <>
      <strong>{t(`approvals.audit.severity.${finding.severity}` as TextKey)}</strong>{' '}
      <span lang={known ? undefined : 'en'}>
        {known ? t(`approvals.audit.finding.${finding.code}` as TextKey) : finding.detail}
        {finding.pseudonym && (
          <>
            {' · '}
            <span className="mono nowrap">{finding.pseudonym}</span>
          </>
        )}
      </span>
    </>
  )
  if (finding.request_id === null) return <div className="audit-finding">{text}</div>
  const id = finding.request_id
  return (
    <button type="button" className="audit-finding" onClick={() => onPick(id)}>
      {text}
      <span className="audit-go">
        {t('approvals.audit.goShort')} <span aria-hidden="true">→</span>
      </span>
    </button>
  )
}

export function AuditFindings({
  findings,
  onPick,
}: {
  findings: readonly AuditFinding[]
  // Open this request in the queue.
  onPick: (id: number) => void
}) {
  const { t } = useI18n()
  return (
    <ul className="audit-findings" aria-label={t('approvals.audit.findings')}>
      {sortedFindings(findings).map((finding, index) => (
        <li key={index} className={finding.severity === 'violation' ? 'bad' : 'warn'}>
          <FindingLine finding={finding} onPick={onPick} />
        </li>
      ))}
    </ul>
  )
}
