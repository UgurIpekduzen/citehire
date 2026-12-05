// No text of the interface holds a semicolon (decided 2026-12-05): in a
// short line on a screen it reads as written for a document, not said to
// a person. Two thoughts are two sentences, or one joined by a comma or a
// word.
import { describe, expect, it } from 'vitest'
import { dictionaries } from '../locales'

describe('the punctuation of the texts', () => {
  for (const lang of ['tr', 'en'] as const) {
    it(`holds no semicolon in ${lang}`, () => {
      const found = Object.entries(dictionaries[lang])
        .filter(([, text]) => text.includes(';'))
        .map(([key]) => key)
      expect(found).toEqual([])
    })
  }
})
