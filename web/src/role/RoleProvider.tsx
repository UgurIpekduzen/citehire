import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { ROLES, RoleContext, type Role, type RoleState } from './context'

// Kept for the open tab: a reload does not ask again, a new tab does.
const ROLE_KEY = 'citehire.role'

function stored(): Role | null {
  try {
    const kept = window.sessionStorage.getItem(ROLE_KEY)
    return ROLES.find((role) => role === kept) ?? null
  } catch {
    return null
  }
}

function remember(role: Role | null): void {
  try {
    if (role === null) window.sessionStorage.removeItem(ROLE_KEY)
    else window.sessionStorage.setItem(ROLE_KEY, role)
  } catch {
    // Storage closed: the choice holds until the page is reloaded.
  }
}

export function RoleProvider({ children, initial }: { children: ReactNode; initial?: Role | null }) {
  const [role, setRole] = useState<Role | null>(() => (initial === undefined ? stored() : initial))
  const pick = useCallback((next: Role | null) => {
    setRole(next)
    remember(next)
  }, [])
  const value = useMemo<RoleState>(() => ({ role, pick }), [role, pick])
  return <RoleContext.Provider value={value}>{children}</RoleContext.Provider>
}
