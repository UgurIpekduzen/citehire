// Light or dark.
//
// The page starts in the system's setting. The button in the header switches
// to the other theme, and from then on the choice is the user's and is
// remembered: until a choice is made, the page follows the system.

export type Theme = 'light' | 'dark'

export const THEME_STORAGE_KEY = 'citehire.theme'

export function isTheme(value: unknown): value is Theme {
  return value === 'light' || value === 'dark'
}

// No choice yet (null) means the system's setting.
export function resolveTheme(choice: Theme | null, systemDark: boolean): Theme {
  return choice ?? (systemDark ? 'dark' : 'light')
}

export function otherTheme(theme: Theme): Theme {
  return theme === 'dark' ? 'light' : 'dark'
}

// Anything but light or dark is no choice: an older "system" value included.
export function readStoredTheme(storage: Pick<Storage, 'getItem'> | null): Theme | null {
  try {
    const value = storage?.getItem(THEME_STORAGE_KEY)
    return isTheme(value) ? value : null
  } catch {
    return null
  }
}

export function writeStoredTheme(
  storage: Pick<Storage, 'setItem'> | null,
  theme: Theme,
): boolean {
  try {
    storage?.setItem(THEME_STORAGE_KEY, theme)
    return storage !== null
  } catch {
    return false
  }
}
