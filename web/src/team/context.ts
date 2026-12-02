import { createContext, useContext } from 'react'
import type { Member } from '../api/client'

// The hiring team and the person this tab works as. The person is picked in
// the top bar and every screen that asks, decides or erases uses it. It
// tells the people of the team apart in the records; it does not prove who
// is at the keyboard (there is no login).
export interface TeamState {
  // null: not read yet, or no API key to read it with.
  members: Member[] | null
  // The person picked in this tab, while they are on the list.
  me: Member | null
  pick: (id: number | null) => void
  // Read the list again (after a change on the System page).
  reload: () => Promise<void>
}

export const TeamContext = createContext<TeamState | null>(null)

export function useTeam(): TeamState {
  const value = useContext(TeamContext)
  if (value === null) throw new Error('useTeam needs a TeamProvider')
  return value
}
