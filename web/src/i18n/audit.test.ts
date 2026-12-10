/// <reference types="node" />
// The audit of the texts of the interface, in both languages.
//
// What a person checking the translations would look at, as tests: no text
// left untranslated, one word for one thing, no text written into a screen
// by hand, no text nobody uses, and no raw key or unfilled {value} on any
// screen. The checklist built from these is in docs/i18n-audit.md.

import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { dictionaries } from '../locales'

const SRC = join(__dirname, '..')

function files(dir: string, ending: RegExp): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) return files(path, ending)
    return ending.test(entry.name) && !/\.test\./.test(entry.name) ? [path] : []
  })
}

const keys = Object.keys(dictionaries.tr)

// Texts that are the same in both languages on purpose: names, codes and
// the names of the languages themselves.
const SAME = new Set([
  'common.app',
  'common.lang.tr',
  'common.lang.en',
  'approvals.lang.tr',
  'approvals.lang.en',
  'status.c.api',
  'status.c.ocr',
  // The year's hint of a date box: four letters Y in both languages.
  'common.date.year',
])

describe('translations', () => {
  it('has no Turkish text that was left in English, or the other way round', () => {
    // A text of nothing but {values} and punctuation has no words to translate.
    const wordless = (text: string) => !/\p{L}/u.test(text.replace(/\{\w+\}/g, ''))
    const same = keys.filter(
      (key) =>
        dictionaries.tr[key] === dictionaries.en[key] &&
        !SAME.has(key) &&
        !wordless(dictionaries.en[key]),
    )
    expect(same).toEqual([])
  })

  it('uses a Turkish word with every term that has one (one word for one thing)', () => {
    // English term, the Turkish stem that must go with it, and why.
    const glossary: [RegExp, RegExp, string][] = [
      [/\bpool\b/i, /havuz/i, 'pool'],
      [/shortlist/i, /kısa liste/i, 'shortlist'],
      [/\bcandidates?\b/i, /aday/i, 'candidate'],
      [/requirements?/i, /gereksinim/i, 'requirement'],
      [/identity/i, /kimlik/i, 'identity'],
      [/\bquotes?\b/i, /alıntı/i, 'quote'],
      [/scor(?:e|ing)/i, /skor/i, 'score'],
      [/evidence/i, /kanıt/i, 'evidence'],
      [/invitations?/i, /davet/i, 'invitation'],
      [/interview|discussion/i, /görüşme/i, 'interview'],
      [/approv/i, /onay/i, 'approval'],
      [/\baudit\b/i, /denetim/i, 'audit'],
    ]
    // Where one language says it with another word, on purpose.
    const apart = new Set<string>()
    // The names of the {values} are not words of the text.
    const words = (text: string) => text.replace(/\{\w+\}/g, '')
    const found: string[] = []
    for (const key of keys) {
      if (apart.has(key)) continue
      for (const [en, tr, term] of glossary) {
        if (en.test(words(dictionaries.en[key])) !== tr.test(words(dictionaries.tr[key]))) {
          found.push(`${key} (${term}): "${dictionaries.en[key]}" / "${dictionaries.tr[key]}"`)
        }
      }
    }
    expect(found).toEqual([])
  })

  it('writes the same punctuation at the end of both texts', () => {
    const differ = keys.filter((key) => {
      const end = (text: string) => (/[.:!?…]$/.test(text.trim()) ? text.trim().slice(-1) : '')
      return end(dictionaries.tr[key]) !== end(dictionaries.en[key])
    })
    expect(differ).toEqual([])
  })

  it('keeps the commands and file names of both languages the same', () => {
    const ticks = (text: string) => (text.match(/`[^`]+`/g) ?? []).sort()
    for (const key of keys) {
      expect(ticks(dictionaries.en[key]), key).toEqual(ticks(dictionaries.tr[key]))
    }
  })
})

describe('the code of the screens', () => {
  const sources = files(SRC, /\.tsx$/)

  it('writes no text of a screen by hand', () => {
    const found: string[] = []
    for (const path of sources) {
      const lines = readFileSync(path, 'utf8').split('\n')
      lines.forEach((line, index) => {
        const where = `${path.replace(SRC, 'src')}:${index + 1}: ${line.trim()}`
        // Text between tags on one line.
        for (const match of line.matchAll(/(?<![=-])>([^<>{}]*)</g)) {
          if (/\p{L}/u.test(match[1])) found.push(where)
        }
        // Words in the attributes people read or hear.
        for (const match of line.matchAll(/\b(?:placeholder|aria-label|title|alt)="([^"]*)"/g)) {
          if (/\p{L}/u.test(match[1])) found.push(where)
        }
        // A line of nothing but text inside a tag (text that runs on).
        const text = line.trim()
        if (
          /^[A-ZÇĞİÖŞÜ][^{}<>=;()/*`]* [^{}<>=;()/*`]*[a-zçğıöşü][^{}<>=;()`]*$/.test(text) &&
          !/^(export|import|const|let|type|interface|return|function|case|if|else)\b/.test(text)
        ) {
          found.push(where)
        }
      })
    }
    expect(found).toEqual([])
  })

  // One clock in both languages: the time boxes take a 24-hour time and
  // the working hours are written so, while the English calendar showed
  // "1:00 PM", the language's own clock. Every time on a screen is 24-hour.
  it('writes every time on a 24-hour clock', () => {
    const found: string[] = []
    for (const path of files(SRC, /\.tsx?$/)) {
      const code = readFileSync(path, 'utf8')
      for (const match of code.matchAll(/Intl\.DateTimeFormat\([^,]+,\s*\{([^}]*)\}/g)) {
        if (/\b(hour|timeStyle):/.test(match[1]) && !/hourCycle: 'h23'/.test(match[1])) {
          found.push(`${path.replace(SRC, 'src')}: ${match[0].replace(/\s+/g, ' ')}`)
        }
      }
    }
    expect(found).toEqual([])
  })

  it('uses every text, and every key it uses exists', () => {
    // The reason, detail and note tables, the lines of the approval events,
    // the downloaded report and the rows it shares with the page, and the tip
    // of the reserve chip are plain .ts files that name texts by key.
    const named = [...sources, ...files(SRC, /(?:reason|detail|note|events|report|signalRows|checks|candidateReport|reserveTip)\.ts$/)]
    const code = named.map((path) => readFileSync(path, 'utf8')).join('\n')
    const used = new Set([...code.matchAll(/['"`]([a-z]+\.[A-Za-z_.]+)['"`]/g)].map((m) => m[1]))
    const prefixes = [...code.matchAll(/`([a-z]+\.[A-Za-z_.]*)\$\{/g)].map((m) => m[1])
    const unused = keys.filter(
      (key) => !used.has(key) && !prefixes.some((prefix) => key.startsWith(prefix)),
    )
    expect(unused).toEqual([])
    const missing = [...used].filter(
      (key) =>
        /^(common|pool|job|shortlist|candidate|approvals|status)\./.test(key) &&
        !keys.includes(key) &&
        !prefixes.some((prefix) => key.startsWith(prefix)) &&
        !keys.some((k) => k.startsWith(`${key}.`)),
    )
    expect(missing).toEqual([])
  })

  it('has a text for every key a template builds', () => {
    const wanted: Record<string, string[]> = {
      'status.c.': ['api', 'model', 'ocr', 'profiles', 'identity', 'tools', 'mail', 'traces'],
      'status.startup.': ['ollama_version', 'model_digest', 'context_window', 'data_mode'],
      'status.mode.': ['demo', 'real', 'invalid'],
      'candidate.status.': ['met', 'partial', 'not_met', 'unknown'],
      'candidate.answer.': ['yes', 'no', 'unknown', 'refuse'],
      'candidate.evidence.': ['required', 'preferred'],
      'job.category.': [
        'gender', 'age', 'military_service', 'marital_status', 'family', 'religion', 'disability',
      ],
      'approvals.reason.': [
        'first_interview', 'second_interview', 'technical_interview', 'offer_discussion',
      ],
      'approvals.state.': ['pending', 'approved', 'sent', 'rejected'],
      'approvals.audit.': ['requested', 'approved', 'rejected', 'sent'],
      'approvals.audit.severity.': ['violation', 'warning'],
      'approvals.audit.finding.': [
        'run-not-approved', 'opened-not-approved', 'opening-without-request', 'opening-unknown-request',
        'opened-other-candidate', 'opened-under-other-approver', 'approved-without-approver',
        'approved-without-time', 'times-out-of-order', 'carried-out-without-opening', 'stuck',
        'refusal-burst',
      ],
    }
    const missing = Object.entries(wanted).flatMap(([prefix, ends]) =>
      ends.filter((end) => !keys.includes(prefix + end)).map((end) => prefix + end),
    )
    expect(missing).toEqual([])
  })
})
