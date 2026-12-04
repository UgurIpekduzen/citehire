import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useI18n } from '../i18n/context'
import { useTeam } from '../team/context'

// The person this tab works as, picked from the hiring team in the top bar.
// Approvals, answers about years and erasures carry this name. With no API
// key there is no list to pick from, so nothing is shown; with an empty
// list it leads to the System page, where the team is kept.
// On a phone the closed picker showed "Deniz · Rec…": there it lists the
// names alone (they are unique on the list).
const NARROW = '(max-width: 720px)'

function narrowNow(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia(NARROW).matches
}

export function PersonPicker() {
  const { t } = useI18n()
  const { members, me, pick } = useTeam()
  const [narrow, setNarrow] = useState(narrowNow)

  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const query = window.matchMedia(NARROW)
    const follow = () => setNarrow(query.matches)
    query.addEventListener('change', follow)
    return () => query.removeEventListener('change', follow)
  }, [])

  if (members === null) return null
  if (members.length === 0) {
    return (
      <Link className="person-empty" to="/status#team">
        {t('common.person.empty')}
      </Link>
    )
  }
  return (
    <label className="person">
      <span className="visually-hidden">{t('common.person.label')}</span>
      <select
        className={me === null ? 'person-select none' : 'person-select'}
        value={me?.id ?? ''}
        onChange={(event) => pick(event.target.value === '' ? null : Number(event.target.value))}
      >
        <option value="">{t('common.person.pick')}</option>
        {members.map((member) => (
          <option key={member.id} value={member.id}>
            {narrow ? member.name : t('common.person.option', { name: member.name, role: member.role })}
          </option>
        ))}
      </select>
    </label>
  )
}
