// The three inputs of a candidate's identity, used at upload and when an
// uncertain CV is confirmed. What is typed stays in this page's memory until
// it is sent; the browser is asked not to remember it, and nothing the
// server stores is ever shown in these boxes.
import { useState } from 'react'
import type { IdentityInput } from '../api/client'
import { useI18n } from '../i18n/context'
import { COUNTRIES, DEFAULT_COUNTRY, joinPhone } from '../lib/phone'

export function IdentityFields({
  value,
  onChange,
  disabled,
  focusName,
}: {
  value: IdentityInput
  onChange: (next: IdentityInput) => void
  disabled?: boolean
  // Move to the first box when the fields appear (the browser then scrolls
  // them into view).
  focusName?: boolean
}) {
  const { t, lang } = useI18n()
  const [country, setCountry] = useState(DEFAULT_COUNTRY)
  // The number as typed; what is sent holds the code as well. An emptied
  // value (the CV went in) empties the box.
  const [number, setNumber] = useState('')
  const typed = value.phone === '' ? '' : number
  const names = new Intl.DisplayNames([lang], { type: 'region' })
  const codeOf = (iso: string) => COUNTRIES.find((c) => c.iso === iso)?.code ?? ''
  const phone = (iso: string, text: string) => {
    setCountry(iso)
    setNumber(text)
    onChange({ ...value, phone: joinPhone(codeOf(iso), text) })
  }
  const fields = [
    { key: 'name', label: t('pool.identity.name'), max: 120, type: 'text' },
    { key: 'email', label: t('pool.identity.email'), max: 200, type: 'email' },
  ] as const
  return (
    <div className="grid-form">
      {fields.map((field) => (
        <label className="field" key={field.key}>
          <span className="field-label">{field.label}</span>
          <input
            className="boxed"
            autoFocus={focusName && field.key === 'name'}
            type={field.type}
            autoComplete="off"
            translate="no"
            maxLength={field.max}
            disabled={disabled}
            value={value[field.key]}
            onChange={(event) => onChange({ ...value, [field.key]: event.target.value })}
          />
        </label>
      ))}
      <div className="field">
        <span className="field-label" aria-hidden="true">
          {t('pool.identity.phone')}
        </span>
        <div className="phone">
          <select
            aria-label={t('pool.identity.country')}
            disabled={disabled}
            value={country}
            onChange={(event) => phone(event.target.value, typed)}
          >
            {COUNTRIES.map((c) => (
              <option key={c.iso} value={c.iso} data-tip={names.of(c.iso)}>
                {c.iso} +{c.code}
              </option>
            ))}
          </select>
          <input
            className="boxed"
            aria-label={t('pool.identity.phone')}
            type="tel"
            autoComplete="off"
            translate="no"
            maxLength={30}
            disabled={disabled}
            value={typed}
            onChange={(event) => phone(country, event.target.value)}
          />
        </div>
      </div>
    </div>
  )
}
