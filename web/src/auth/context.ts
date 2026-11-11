import { createContext, useContext } from 'react'

// The API key of the approval screen. The value is never handed to a
// component: they ask whether there is one, save one or forget it.
export interface AuthState {
  hasToken: boolean
  save: (token: string) => void
  forget: () => void
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const value = useContext(AuthContext)
  if (value === null) throw new Error('useAuth needs an AuthProvider')
  return value
}
