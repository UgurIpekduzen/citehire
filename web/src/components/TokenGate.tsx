import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { Coded } from './Coded'

// What a screen shows in place of a guarded action when the browser holds no
// key (the approval queue, the interviews, a posting read in the cloud and
// the like). It asks for nothing: the browser is signed in by the link the
// application opens or prints when it starts (../auth/devKey), and a key is
// never typed (decided 2026-12-09).
export function TokenGate({
  message,
  text = 'approvals.token.text',
}: {
  message: TextKey | null
  // Why this screen asks for it.
  text?: TextKey
}) {
  const { t } = useI18n()
  return (
    <section className="card stack" aria-labelledby="token-title">
      <h2 id="token-title" className="h2">
        {t('approvals.token.title')}
      </h2>
      {message && (
        <p className="notice bad" role="alert">
          <Coded text={t(message)} />
        </p>
      )}
      <p className="muted small">
        <Coded text={t(text)} />
      </p>
      <p className="small">{t('approvals.token.link')}</p>
    </section>
  )
}
