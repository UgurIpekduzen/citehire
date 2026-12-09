import { describe, expect, it } from 'vitest'
import { dictionaries } from '../locales'
import { translate } from '../i18n/translate'
import { setName } from './report'

// The same strict lookup the interface uses while developing.
const t = (key: Parameters<typeof translate>[2]) =>
  translate(dictionaries, 'en', key, {}, true)

describe('setName', () => {
  it('gives the text of a known set', () => {
    expect(setName(t, 'dev')).toBe('Development postings')
  })

  it('shows the name of a set it has no text for', () => {
    // Sets named by a one-off run stay in the history file.
    expect(setName(t, 'cloud7')).toBe('cloud7')
  })
})
