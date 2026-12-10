import { describe, expect, it } from 'vitest'
import { languageName } from './languageName'

describe('languageName', () => {
  it('names a language in the screen language', () => {
    expect(languageName('en', 'tr')).toBe('İngilizce')
    expect(languageName('tr', 'en')).toBe('Turkish')
  })

  it('gives a code it cannot name as it is', () => {
    expect(languageName('not a code', 'tr')).toBe('not a code')
  })
})
