import { useI18n } from '../i18n/context'

// The screens of the later tasks are in the menu already (as in the design)
// and say so, instead of leading nowhere.
export function NotBuilt({ title, task }: { title: string; task: number }) {
  const { t } = useI18n()
  return (
    <section className="card stack">
      <h1 className="h1">{title}</h1>
      <h2 className="h2">{t('common.notBuilt.title')}</h2>
      <p className="muted">{t('common.notBuilt.text', { task })}</p>
    </section>
  )
}
