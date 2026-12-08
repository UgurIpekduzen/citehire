// The screen a new tab opens on: the two roles, each with what it can do.
// Nothing else of the application is shown until one is picked, so no step
// is ever taken without a role.
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { ROLES, useRole, type Role } from '../role/context'

// How many lines each card lists, one text key a line.
const LINES: Record<Role, number> = { recruiter: 5, manager: 4 }

export function RoleChoice() {
  const { t } = useI18n()
  const { pick } = useRole()
  return (
    <div className="role-choice">
      <h1 className="h1">{t('common.role.choose')}</h1>
      <p className="lead">{t('common.role.note')}</p>
      <div className="role-cards">
        {ROLES.map((role) => (
          <section key={role} className="card role-card" aria-labelledby={`role-${role}`}>
            <h2 id={`role-${role}`} className="h2">
              {t(`common.role.${role}`)}
            </h2>
            <ul className="role-can">
              {Array.from({ length: LINES[role] }, (_, line) => (
                <li key={line}>{t(`common.role.${role}.can.${line + 1}` as TextKey)}</li>
              ))}
            </ul>
            <button type="button" className="btn primary wide" onClick={() => pick(role)}>
              {t(`common.role.${role}.start`)}
            </button>
          </section>
        ))}
      </div>
    </div>
  )
}
