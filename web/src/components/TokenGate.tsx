import { useState } from 'react'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { Coded } from './Coded'

// The key the guarded endpoints need, asked for on the screens that use
// them (the approval queue, the interviews and a posting read in the cloud).
export function TokenGate({
  message,
  text = 'approvals.token.text',
}: {
  message: TextKey | null
  // Why this screen asks for it.
  text?: TextKey
}) {
  const { t } = useI18n()
  const { save } = useAuth()
  const [value, setValue] = useState('')
  return (
    <section className="card stack" aria-labelledby="token-title">
      <h2 id="token-title" className="h2">
        {t('approvals.token.title')}
      </h2>
      <p className="muted small">
        <Coded text={t(text)} />
      </p>
      <p className="muted small">{t('approvals.token.link')}</p>
      {message && (
        <p className="notice bad" role="alert">
          <Coded text={t(message)} />
        </p>
      )}
      <form
        className="add"
        onSubmit={(event) => {
          event.preventDefault()
          save(value)
          setValue('')
        }}
      >
        <label className="visually-hidden" htmlFor="token-input">
          {t('approvals.token.label')}
        </label>
        <input
          id="token-input"
          type="password"
          autoComplete="off"
          value={value}
          placeholder={t('approvals.token.label')}
          onChange={(event) => setValue(event.target.value)}
        />
        <button type="submit" className="btn primary compact">
          {t('approvals.token.save')}
        </button>
      </form>
    </section>
  )
}
