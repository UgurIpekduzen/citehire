// The role of the tab in the top bar. One press goes back to the choice
// screen; the address stays, so the same page opens in the other role.
import { useI18n } from '../i18n/context'
import { useRole } from '../role/context'

export function RoleSwitch() {
  const { t } = useI18n()
  const { role, pick } = useRole()
  if (role === null) return null
  const name = t(`common.role.${role}`)
  return (
    <button type="button" className="role-switch" aria-label={t('common.role.change', { role: name })} onClick={() => pick(null)}>
      <span>{name}</span>
      <span aria-hidden="true">⇄</span>
    </button>
  )
}
