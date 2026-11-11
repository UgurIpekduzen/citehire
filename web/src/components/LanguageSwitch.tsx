import { LANGS } from '../i18n/lang'
import { useI18n } from '../i18n/context'

export function LanguageSwitch() {
  const { lang, setLang, t } = useI18n()
  return (
    <div
      role="group"
      aria-label={t('common.lang.label')}
      className="seg"
      data-active={lang}
    >
      {/* The dark pill slides to the chosen language (see index.css). */}
      <span className="seg-thumb" aria-hidden="true" />
      {LANGS.map((code) => (
        <button
          key={code}
          type="button"
          lang={code}
          aria-pressed={lang === code}
          className={lang === code ? 'seg-btn on' : 'seg-btn'}
          onClick={() => setLang(code)}
        >
          {t(code === 'tr' ? 'common.lang.tr' : 'common.lang.en')}
        </button>
      ))}
    </div>
  )
}
