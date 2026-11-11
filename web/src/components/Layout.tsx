import { NavLink, Outlet } from 'react-router'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { LanguageSwitch } from './LanguageSwitch'
import { ThemeToggle } from './ThemeToggle'

const SCREENS: readonly { to: string; label: TextKey }[] = [
  { to: '/', label: 'common.nav.pool' },
  { to: '/job', label: 'common.nav.job' },
  { to: '/shortlist', label: 'common.nav.shortlist' },
  { to: '/approvals', label: 'common.nav.approvals' },
  { to: '/status', label: 'common.nav.status' },
]

export function Layout() {
  const { t } = useI18n()
  return (
    <div className="app">
      <a className="skip" href="#main">
        {t('common.skip')}
      </a>
      <header className="topbar">
        <div className="brand">
          <span className="brand-dot" aria-hidden="true" />
          <span className="brand-name">{t('common.app')}</span>
        </div>
        <nav aria-label={t('common.nav.label')} className="nav-list">
          {SCREENS.map((screen) => (
            <NavLink
              key={screen.to}
              to={screen.to}
              end={screen.to === '/'}
              className={({ isActive }) => (isActive ? 'nav on' : 'nav')}
            >
              {t(screen.label)}
            </NavLink>
          ))}
        </nav>
        <div className="tools">
          <ThemeToggle />
          <LanguageSwitch />
        </div>
      </header>
      <main id="main" className="page">
        <Outlet />
      </main>
    </div>
  )
}
