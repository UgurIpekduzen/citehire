import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { dictionaries, type TextKey } from '../locales'
import { I18nContext, type I18n } from './context'
import {
  readStoredLang,
  resolveInitialLang,
  writeStoredLang,
  type Lang,
} from './lang'
import { formatNumber, translate, type Dictionaries } from './translate'

function browserStorage(): Storage | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

export function I18nProvider({
  children,
  texts = dictionaries,
  initial,
}: {
  children: ReactNode
  texts?: Dictionaries
  initial?: Lang
}) {
  // The choice lives in state: changing it re-renders the texts only, so the
  // address, the scroll position and what was typed in a form stay (rule 3).
  const [lang, setLangState] = useState<Lang>(
    () =>
      initial ??
      resolveInitialLang({
        search: window.location.search,
        stored: readStoredLang(browserStorage()),
        languages: navigator.languages?.length
          ? navigator.languages
          : [navigator.language ?? 'en'],
      }),
  )

  useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])

  const setLang = useCallback((next: Lang) => {
    setLangState(next)
    writeStoredLang(browserStorage(), next)
  }, [])

  const value = useMemo<I18n>(
    () => ({
      lang,
      setLang,
      t: (key: TextKey, params) =>
        translate(texts, lang, key, params, import.meta.env.DEV),
      number: (n, digits) => formatNumber(lang, n, digits),
    }),
    [lang, setLang, texts],
  )

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}
