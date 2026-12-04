// The order and the counting sentence of the findings of the record audit
// of the approvals: shared by the band of the approval page and the
// identity store's card on the System page.
import type { AuditFinding } from '../api/client'
import type { I18n } from '../i18n/context'

/** The findings, violations first, then warnings, each in the audit's order. */
export function sortedFindings(findings: readonly AuditFinding[] | undefined): AuditFinding[] {
  return [...(findings ?? [])].sort(
    (a, b) => Number(a.severity === 'warning') - Number(b.severity === 'warning'),
  )
}

/** The sentence that counts the findings: violations, warnings or both. */
export function findingsTitle(
  { t, number }: Pick<I18n, 't' | 'number'>,
  violations: number,
  warnings: number,
): string {
  const params = { violations: number(violations), warnings: number(warnings) }
  if (violations > 0 && warnings > 0) return t('approvals.audit.banner.both', params)
  return violations > 0 ? t('approvals.audit.banner.violations', params) : t('approvals.audit.banner.warnings', params)
}
