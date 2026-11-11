// Which language the interface starts in, and how the choice is kept.
// The rules are the ones drawn in the design ("Dil seçici davranışı"):
// the address first, then the saved choice, then the browser's language.

export type Lang = 'tr' | 'en'

export const LANGS: readonly Lang[] = ['tr', 'en']

// Stored under the project's own name, not the earlier prototype's "rai".
export const LANG_STORAGE_KEY = 'citehire.lang'

export function isLang(value: unknown): value is Lang {
  return value === 'tr' || value === 'en'
}

// A browser whose first language is Turkish gets Turkish, everything else
// English: the interface exists in these two languages only.
export function fromBrowser(languages: readonly string[]): Lang {
  const first = (languages[0] ?? '').toLowerCase()
  return first.startsWith('tr') ? 'tr' : 'en'
}

export function fromAddress(search: string): Lang | null {
  const value = new URLSearchParams(search).get('lang')
  return isLang(value) ? value : null
}

export function resolveInitialLang(input: {
  search: string
  stored: string | null
  languages: readonly string[]
}): Lang {
  return (
    fromAddress(input.search) ??
    (isLang(input.stored) ? input.stored : null) ??
    fromBrowser(input.languages)
  )
}

// Storage can be closed (a private window, blocked site data): reading then
// gives nothing and writing reports failure; the choice still holds for the
// open tab because the page keeps it in its state.
export function readStoredLang(storage: Pick<Storage, 'getItem'> | null): string | null {
  try {
    return storage?.getItem(LANG_STORAGE_KEY) ?? null
  } catch {
    return null
  }
}

export function writeStoredLang(
  storage: Pick<Storage, 'setItem'> | null,
  lang: Lang,
): boolean {
  try {
    storage?.setItem(LANG_STORAGE_KEY, lang)
    return storage !== null
  } catch {
    return false
  }
}
