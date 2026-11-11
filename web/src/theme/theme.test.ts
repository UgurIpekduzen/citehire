import { describe, expect, it } from 'vitest'
import {
  isTheme,
  otherTheme,
  readStoredTheme,
  resolveTheme,
  THEME_STORAGE_KEY,
  writeStoredTheme,
} from './theme'

describe('the theme', () => {
  it('follows the system until a choice is made', () => {
    expect(resolveTheme(null, true)).toBe('dark')
    expect(resolveTheme(null, false)).toBe('light')
  })

  it('keeps an explicit choice whatever the system says', () => {
    expect(resolveTheme('light', true)).toBe('light')
    expect(resolveTheme('dark', false)).toBe('dark')
  })

  it('switches to the other theme', () => {
    expect(otherTheme('light')).toBe('dark')
    expect(otherTheme('dark')).toBe('light')
  })

  it('reads a saved choice and treats anything else as no choice', () => {
    const storage = (value: string | null) => ({ getItem: () => value })
    expect(readStoredTheme(storage('dark'))).toBe('dark')
    expect(readStoredTheme(storage('light'))).toBe('light')
    expect(readStoredTheme(storage('purple'))).toBeNull()
    // An older version of the page saved "system" for "no choice".
    expect(readStoredTheme(storage('system'))).toBeNull()
    expect(readStoredTheme(storage(null))).toBeNull()
    expect(readStoredTheme(null)).toBeNull()
    expect(isTheme('light')).toBe(true)
  })

  it('survives storage that is closed', () => {
    const closed = {
      getItem: () => {
        throw new Error('blocked')
      },
      setItem: () => {
        throw new Error('blocked')
      },
    }
    expect(readStoredTheme(closed)).toBeNull()
    expect(writeStoredTheme(closed, 'dark')).toBe(false)
  })

  it('saves under the project key', () => {
    const seen: string[][] = []
    writeStoredTheme({ setItem: (k, v) => void seen.push([k, v]) }, 'dark')
    expect(seen).toEqual([[THEME_STORAGE_KEY, 'dark']])
  })
})
