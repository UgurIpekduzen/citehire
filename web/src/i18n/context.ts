import { createContext, useContext } from 'react'
import type { TextKey } from '../locales'
import type { Lang } from './lang'

export interface I18n {
  lang: Lang
  setLang: (lang: Lang) => void
  t: (key: TextKey, params?: Readonly<Record<string, string | number>>) => string
  number: (value: number, digits?: number) => string
}

export const I18nContext = createContext<I18n | null>(null)

export function useI18n(): I18n {
  const value = useContext(I18nContext)
  if (value === null) throw new Error('useI18n needs an I18nProvider')
  return value
}
