import { useMemo, useState, type InputHTMLAttributes } from 'react'
import { SuggestField } from './SuggestField'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'

// A box for the time zone, read the way a person names a place. The
// server keeps a zone by its code (Europe/Istanbul); the list showed those
// codes as they are, with underscores and English region names
// ("Europe/Isle_of_Man"). Here a zone is its city, its region in the screen's
// language and its offset from UTC ("Istanbul · Avrupa · UTC+03:00"), and it
// is found by its city, its region or its code, with or without the Turkish
// letters ("istanbul" finds "İstanbul" too).
//
// The code still goes to the server: a picked or typed name is turned back
// into its code. Text that names no zone goes as typed, and the server says
// that the zone is not known.

// The zones the browser knows; none when it cannot tell (the server still
// checks the name).
function zoneNames(): string[] {
  try {
    return Intl.supportedValuesOf('timeZone')
  } catch {
    return []
  }
}

// The offset of a zone from UTC today, as "UTC+03:00".
function offsetOf(zone: string): string {
  try {
    const name =
      new Intl.DateTimeFormat('en', { timeZone: zone, timeZoneName: 'longOffset' })
        .formatToParts(new Date())
        .find((part) => part.type === 'timeZoneName')?.value ?? ''
    return name === 'GMT' ? 'UTC+00:00' : name.replace('GMT', 'UTC')
  } catch {
    return ''
  }
}

// A text made comparable: lower case in the language, without accents, the
// dotless i read as i.
function foldFor(lang: string): (text: string) => string {
  return (text) =>
    text
      .toLocaleLowerCase(lang)
      .normalize('NFD')
      .replace(/\p{M}/gu, '')
      .replace(/ı/g, 'i')
}

export function ZoneField({
  value,
  onChange,
  ...input
}: {
  value: string
  onChange: (zone: string) => void
} & Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'onChange'>) {
  const { t, lang } = useI18n()

  // Each zone's name for a person, both ways, in the order of region and
  // city. Made once a language: there are about 400 zones.
  const zones = useMemo(() => {
    const byName = new Map<string, string>()
    const byCode = new Map<string, string>()
    const parts = new Map<string, { city: string; region: string; offset: string }>()
    const all = zoneNames().map((code) => {
      const segments = code.split('/')
      const region = segments.length > 1 ? t(`common.zone.${segments[0]}` as TextKey) : ''
      const place = segments.slice(1).map((s) => s.replace(/_/g, ' '))
      // A three-part code is a city in a country: "La Rioja (Argentina)".
      const city = place.length > 1 ? `${place[place.length - 1]} (${place[0]})` : place[0] ?? code
      const offset = offsetOf(code)
      const name = [city, region, offset].filter(Boolean).join(' · ')
      byName.set(name, code)
      byCode.set(code, name)
      parts.set(name, { city, region, offset })
      return name
    })
    return { names: all, byName, byCode, parts }
  }, [t])

  const fold = useMemo(() => foldFor(lang), [lang])
  const shown = (code: string) => zones.byCode.get(code) ?? code
  const [text, setText] = useState(() => shown(value))

  // A zone set from outside or a new language shows by its name; a name
  // being typed is left alone. Adjusted while drawing, as in DateField.
  const [seen, setSeen] = useState({ value, names: zones })
  if (seen.value !== value || seen.names !== zones) {
    setSeen({ value, names: zones })
    if (codeOf(text) !== value || seen.names !== zones) setText(shown(value))
  }

  // The code a text names: a zone's name for a person or its code, in any
  // case; else the text itself.
  function codeOf(typed: string): string {
    const trimmed = typed.trim()
    if (zones.byName.has(trimmed)) return zones.byName.get(trimmed)!
    const code = [...zones.byCode.keys()].find((c) => c.toLowerCase() === trimmed.toLowerCase())
    return code ?? trimmed
  }

  return (
    <SuggestField
      {...input}
      value={text}
      options={zones.names}
      fold={fold}
      searchOf={(name) => `${name} ${zones.byName.get(name) ?? ''}`}
      render={(name) => {
        const part = zones.parts.get(name)
        return part ? (
          <span className="zone-item">
            <span>{part.city}</span>
            <span className="muted small">{[part.region, part.offset].filter(Boolean).join(' · ')}</span>
          </span>
        ) : (
          name
        )
      }}
      onChange={(typed) => {
        setText(typed)
        onChange(codeOf(typed))
      }}
    />
  )
}
