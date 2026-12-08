import { useCallback, useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from 'react'
import { setAuthToken } from '../api/client'
import { AuthContext, type AuthState } from './context'

export const TOKEN_STORAGE_KEY = 'citehire.token'

function read(): string | null {
  try {
    // A key kept by an earlier version lived in the tab's storage only.
    return (
      window.localStorage.getItem(TOKEN_STORAGE_KEY) ??
      window.sessionStorage.getItem(TOKEN_STORAGE_KEY)
    )
  } catch {
    return null
  }
}

function write(token: string | null): void {
  try {
    window.sessionStorage.removeItem(TOKEN_STORAGE_KEY)
    if (token === null) window.localStorage.removeItem(TOKEN_STORAGE_KEY)
    else window.localStorage.setItem(TOKEN_STORAGE_KEY, token)
  } catch {
    // Storage closed: the key then lives until the page is reloaded.
  }
}

// Kept for the browser (localStorage), as decided on 2026-11-12: the key is
// typed once and stays until it is forgotten, also when the tab is closed. The cost: anyone who uses this browser profile can read it, and so
// can any script of the page, which is why the page loads no script from
// elsewhere and the key is not put in the address or in a message. The
// "forget" button removes it.
export function AuthProvider({
  children,
  initial,
  devKey,
}: {
  children: ReactNode
  initial?: string | null
  // Development only: the key the dev server gave for the sign-in link (see
  // ./devKey). It is kept for the browser, so the link is opened once, and
  // it replaces a stored one, which may be an old key.
  devKey?: () => Promise<string | null>
}) {
  // The client gets the key at once, not in an effect: effects run
  // children first, so a screen that asks the API in its own effect would
  // otherwise go out without the key (a 401 on the first try).
  const [token, setToken] = useState<string | null>(() => {
    const first = initial !== undefined ? initial : read()
    setAuthToken(first)
    return first
  })

  // A layout effect, because all of them run before the screens' effects.
  // Strict mode takes every effect down and up again: with a plain effect
  // that only cleared, the screens asked a second time with no key, were
  // refused and forgot the stored one (seen 2026-12-09).
  useLayoutEffect(() => {
    setAuthToken(token)
    return () => setAuthToken(null)
  }, [token])

  useEffect(() => {
    if (!devKey) return
    let current = true
    void devKey().then((given) => {
      if (!current || given === null) return
      write(given)
      setAuthToken(given)
      setToken(given)
    })
    return () => {
      current = false
    }
  }, [devKey])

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
