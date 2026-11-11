import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { setAuthToken } from '../api/client'
import { AuthContext, type AuthState } from './context'

export const TOKEN_STORAGE_KEY = 'citehire.token'

function read(): string | null {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY)
  } catch {
    return null
  }
}

function write(token: string | null): void {
  try {
    if (token === null) window.sessionStorage.removeItem(TOKEN_STORAGE_KEY)
    else window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token)
  } catch {
    // Storage closed: the key then lives until the page is reloaded.
  }
}

// Kept for the tab (sessionStorage), not for the machine: it is gone when
// the tab closes. Any script of the page can read sessionStorage, which is
// why the page loads no script from elsewhere and the key is not put in the
// address or in a message.
export function AuthProvider({
  children,
  initial,
}: {
  children: ReactNode
  initial?: string | null
}) {
  // The client gets the key at once, not in an effect: effects run
  // children first, so a screen that asks the API in its own effect would
  // otherwise go out without the key (a 401 on the first try).
  const [token, setToken] = useState<string | null>(() => {
    const first = initial !== undefined ? initial : read()
    setAuthToken(first)
    return first
  })

  // Only the page going away clears it here. A cleanup tied to the key
  // would run before the screens' effects and send their first request
  // without it.
  useEffect(() => () => setAuthToken(null), [])

  const save = useCallback((value: string) => {
    const trimmed = value.trim()
    if (trimmed === '') return
    write(trimmed)
    setAuthToken(trimmed)
    setToken(trimmed)
  }, [])
  const forget = useCallback(() => {
    write(null)
    setAuthToken(null)
    setToken(null)
  }, [])

  const value = useMemo<AuthState>(
    () => ({ hasToken: token !== null, save, forget }),
    [token, save, forget],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
