import { describe, expect, it } from 'vitest'
import { dictionaries } from '../locales'
import {
  formatNumber,
  MissingTranslationError,
  translate,
  type Dictionaries,
} from './translate'

const small: Dictionaries = {
  tr: { 'a.only': 'yalnızca Türkçe', 'a.both': 'Merhaba {name}' },
  en: { 'a.both': 'Hello {name}', 'a.en': 'only English' },
}

describe('translate', () => {
  it('fills in the values', () => {
    expect(translate(small, 'en', 'a.both', { name: 'Ayşe' })).toBe('Hello Ayşe')
    expect(translate(small, 'tr', 'a.both', { name: 'Ayşe' })).toBe('Merhaba Ayşe')
  })

  it('leaves a value that was not given as it is', () => {
    expect(translate(small, 'en', 'a.both')).toBe('Hello {name}')
  })

  it('falls back to English for a missing text in production', () => {
    expect(translate(small, 'tr', 'a.en')).toBe('only English')
    expect(translate(small, 'tr', 'a.nowhere')).toBe('a.nowhere')
  })

  it('writes the form of a word for one and for more', () => {
    const counted: Dictionaries = {
      tr: { n: '{count} kayıt' },
      en: { n: '{count} {count|entry|entries}' },
    }
    expect(translate(counted, 'en', 'n', { count: '1' })).toBe('1 entry')
    expect(translate(counted, 'en', 'n', { count: 2 })).toBe('2 entries')
    expect(translate(counted, 'en', 'n', { count: '0' })).toBe('0 entries')
    expect(translate(counted, 'en', 'n')).toBe('{count} {count|entry|entries}')
  })

  it('fails for a missing text while developing', () => {
    expect(() => translate(small, 'en', 'a.only', {}, true)).toThrow(
      MissingTranslationError,
    )
    expect(() => translate(small, 'tr', 'a.en', {}, true)).toThrow(/missing tr/)
  })
})

describe('formats follow the language', () => {
  it('writes 0,86 and 0.86', () => {
    expect(formatNumber('tr', 0.86, 2)).toBe('0,86')
    expect(formatNumber('en', 0.86, 2)).toBe('0.86')
  })
})

describe('the texts of the interface', () => {
  it('has every Turkish text in English and the other way round', () => {
    const tr = Object.keys(dictionaries.tr).sort()
    const en = Object.keys(dictionaries.en).sort()
    expect(en).toEqual(tr)
  })

  it('has no empty text', () => {
    for (const lang of ['tr', 'en'] as const) {
      for (const [key, text] of Object.entries(dictionaries[lang])) {
        expect(text.trim(), `${lang} ${key}`).not.toBe('')
      }
    }
  })

  it('uses the same {values} in both languages', () => {
    const values = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort()
    for (const key of Object.keys(dictionaries.tr)) {
      expect(values(dictionaries.en[key]), key).toEqual(values(dictionaries.tr[key]))
    }
  })
})
