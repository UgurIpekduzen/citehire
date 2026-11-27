import source from './visible.ts?raw'
import { describe, expect, it } from 'vitest'
import { visible } from './visible'

describe('showing characters that are not seen', () => {
  it('marks a reversing character', () => {
    expect(visible('Python\u202E1000-C')).toBe('Python⟦U+202E⟧1000-C')
  })

  it('marks a zero-width space and the byte order mark', () => {
    expect(visible('a​b﻿c')).toBe('a⟦U+200B⟧b⟦U+FEFF⟧c')
  })

  it('marks a tag character, which sits outside the first plane', () => {
    expect(visible('x\u{E0041}y')).toBe('x⟦U+E0041⟧y')
  })

  it('marks a control character but not a line break or a tab', () => {
    expect(visible('a\u0007b\nc\td')).toBe('a⟦U+0007⟧b\nc\td')
  })

  it('leaves a joiner, ordinary text and Turkish letters as they are', () => {
    const text = 'Şeyma Çağlar 👩‍💻 Python'
    expect(visible(text)).toBe(text)
  })
})

describe('the source of the pattern', () => {
  it('holds no character a reader cannot see', () => {
    // Typed as itself, a zero-width or reversing character hides in the file.
    expect(source).toMatch(/const HIDDEN/)
    // Printable ASCII, line breaks and the two brackets of the mark.
    const odd = [...source].filter((c) => {
      const code = c.codePointAt(0) ?? 0
      return c !== '\n' && !'⟦⟧'.includes(c) && (code < 32 || code > 126)
    })
    expect(odd).toEqual([])
  })
})
