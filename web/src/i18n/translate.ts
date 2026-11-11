// Look a text up in the dictionary of a language.
//
// A missing translation is an error while developing and falls back to
// English in production (rule 8 of the design): a screen with one English
// word is better than a broken screen, but the developer must not miss it.

import type { Lang } from './lang'

export type Dictionary = Readonly<Record<string, string>>
export type Dictionaries = Readonly<Record<Lang, Dictionary>>

export class MissingTranslationError extends Error {
  constructor(lang: Lang, key: string) {
    super(`missing ${lang} translation for "${key}"`)
    this.name = 'MissingTranslationError'
  }
}

export function translate(
  dictionaries: Dictionaries,
  lang: Lang,
  key: string,
  params: Readonly<Record<string, string | number>> = {},
  strict = false,
): string {
  let text = dictionaries[lang][key]
  if (text === undefined) {
    if (strict) throw new MissingTranslationError(lang, key)
    text = dictionaries.en[key] ?? key
  }
  return text.replace(/\{(\w+)\}/g, (whole, name: string) =>
    name in params ? String(params[name]) : whole,
  )
}

// Dates, times and numbers follow the language (rule 5): 0,86 and 0.86.
export function formatNumber(lang: Lang, value: number, digits?: number): string {
  return new Intl.NumberFormat(lang, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value)
}
