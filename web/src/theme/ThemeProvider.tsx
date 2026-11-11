import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ThemeContext, type ThemeState } from './context'
import {
  otherTheme,
  readStoredTheme,
  resolveTheme,
  writeStoredTheme,
  type Theme,
} from './theme'

function browserStorage(): Storage | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

function systemQuery(): MediaQueryList | null {
  return typeof window.matchMedia === 'function'
    ? window.matchMedia('(prefers-color-scheme: dark)')
    : null
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  // null: the user has not chosen, the system decides.
  const [choice, setChoice] = useState<Theme | null>(() =>
    readStoredTheme(browserStorage()),
  )
  const [systemDark, setSystemDark] = useState<boolean>(
    () => systemQuery()?.matches ?? false,
  )

  // Follow the system while the user has made no choice of their own.
  useEffect(() => {
    const query = systemQuery()
    if (query === null) return
    const listener = (event: MediaQueryListEvent) => setSystemDark(event.matches)
    query.addEventListener('change', listener)
    return () => query.removeEventListener('change', listener)
  }, [])

  const theme = resolveTheme(choice, systemDark)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  const toggle = useCallback(() => {
    const next = otherTheme(theme)
    setChoice(next)
    writeStoredTheme(browserStorage(), next)
  }, [theme])

  const value = useMemo<ThemeState>(() => ({ theme, toggle }), [theme, toggle])
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
