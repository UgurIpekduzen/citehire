import { createContext, useContext } from 'react'

// The two roles of the interface and the one this tab works in. The role
// decides which steps the screens offer and is written in the records; it
// is no login, so it does not prove who is at the keyboard.
export type Role = 'recruiter' | 'manager'

export const ROLES: readonly Role[] = ['recruiter', 'manager']

export interface RoleState {
  // null: not picked yet, the choice screen is shown.
  role: Role | null
  pick: (role: Role | null) => void
}

export const RoleContext = createContext<RoleState | null>(null)

export function useRole(): RoleState {
  const value = useContext(RoleContext)
  if (value === null) throw new Error('useRole needs a RoleProvider')
  return value
}
