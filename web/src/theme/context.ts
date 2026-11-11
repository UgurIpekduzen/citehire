import { createContext, useContext } from 'react'
import type { Theme } from './theme'

export interface ThemeState {
  theme: Theme
  toggle: () => void
}

export const ThemeContext = createContext<ThemeState | null>(null)

export function useTheme(): ThemeState {
  const value = useContext(ThemeContext)
  if (value === null) throw new Error('useTheme needs a ThemeProvider')
  return value
}
