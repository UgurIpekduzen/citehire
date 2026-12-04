// No text of the interface sends a person to a terminal (decided
// 2026-12-04): the people who use the application are a hiring team, and
// a command, a settings file or a variable's name is a dead end for them.
// What a person has to do is done in the application; commands stay in
// the README and the docs.
import { describe, expect, it } from 'vitest'
import { dictionaries } from '../locales'

// What a text must not hold: code in backticks, a command of the task
// runner, the settings file, a variable of the configuration.
const FORBIDDEN: [string, RegExp][] = [
  ['backticks', /`/],
  ['a task command', /\btask [a-z]/],
  ['the .env file', /\.env\b/],
  ['a setting', /\bCITEHIRE_|\b[A-Z]{2,}_[A-Z]{2,}\b/],
]

describe('the texts of the interface', () => {
  for (const lang of ['tr', 'en'] as const) {
    it(`name no command in ${lang}`, () => {
      const found = Object.entries(dictionaries[lang]).flatMap(([key, text]) =>
        FORBIDDEN.filter(([, pattern]) => pattern.test(text)).map(([what]) => `${key}: ${what}`),
      )
      expect(found).toEqual([])
    })
  }
})
