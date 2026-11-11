import { describe, expect, it } from 'vitest'
import {
  fromAddress,
  fromBrowser,
  LANG_STORAGE_KEY,
  readStoredLang,
  resolveInitialLang,
  writeStoredLang,
} from './lang'

const base = { search: '', stored: null, languages: ['en-US'] }

describe('the language the interface starts in', () => {
  it('takes the address first, then the saved choice, then the browser', () => {
    expect(
      resolveInitialLang({ search: '?lang=en', stored: 'tr', languages: ['tr'] }),
    ).toBe('en')
    expect(
      resolveInitialLang({ search: '', stored: 'en', languages: ['tr-TR'] }),
    ).toBe('en')
    expect(resolveInitialLang({ ...base, languages: ['tr-TR', 'en'] })).toBe('tr')
  })

  it('gives English to any browser that does not start with Turkish', () => {
    expect(fromBrowser(['de-DE', 'tr'])).toBe('en')
    expect(fromBrowser([])).toBe('en')
    expect(fromBrowser(['TR'])).toBe('tr')
  })

  it('ignores a language it does not have', () => {
    expect(fromAddress('?lang=de')).toBeNull()
    expect(
      resolveInitialLang({ search: '?lang=de', stored: 'fr', languages: ['tr'] }),
    ).toBe('tr')
  })
})

describe('keeping the choice', () => {
  it('writes and reads it under the project key', () => {
    const memory = new Map<string, string>()
    const storage = {
      getItem: (key: string) => memory.get(key) ?? null,
      setItem: (key: string, value: string) => void memory.set(key, value),
    }
    expect(writeStoredLang(storage, 'en')).toBe(true)
    expect(memory.get(LANG_STORAGE_KEY)).toBe('en')
    expect(readStoredLang(storage)).toBe('en')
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
    expect(readStoredLang(closed)).toBeNull()
    expect(writeStoredLang(closed, 'tr')).toBe(false)
    expect(readStoredLang(null)).toBeNull()
    expect(writeStoredLang(null, 'tr')).toBe(false)
  })
})
