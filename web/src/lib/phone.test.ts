import { describe, expect, it } from 'vitest'
import { COUNTRIES, DEFAULT_COUNTRY, joinPhone } from './phone'

describe('a phone with its country code', () => {
  it('puts the code before the number with a space', () => {
    expect(joinPhone('90', '532 201 45 67')).toBe('+90 532 201 45 67')
  })

  it('drops the leading zero of a national number', () => {
    expect(joinPhone('90', ' 0532 201 45 67 ')).toBe('+90 532 201 45 67')
  })

  it('keeps a number that brings its own code', () => {
    expect(joinPhone('90', '+49 170 1234567')).toBe('+49 170 1234567')
  })

  it('is empty with no number', () => {
    expect(joinPhone('90', '  ')).toBe('')
  })

  it('starts on Turkey and names each country once', () => {
    expect(DEFAULT_COUNTRY).toBe('TR')
    expect(COUNTRIES[0]).toEqual({ iso: 'TR', code: '90' })
    expect(new Set(COUNTRIES.map((c) => c.iso)).size).toBe(COUNTRIES.length)
  })
})
