// Said where a step is missing because the tab works in the other role.
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import type { Role } from '../role/context'

// `text` names the steps where "this step" would point at nothing.
export function RoleNote({ needs, text }: { needs: Role; text?: TextKey }) {
  const { t } = useI18n()
  return <p className="muted small role-note">{t(text ?? `common.role.only.${needs}`)}</p>
}
