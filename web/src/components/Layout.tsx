import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, Outlet, useLocation } from 'react-router'
import type { Api } from '../api/client'
import { useApi } from '../api/context'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { useRole } from '../role/context'
import { LanguageSwitch } from './LanguageSwitch'
import { RoleChoice } from './RoleChoice'
import { RoleSwitch } from './RoleSwitch'
import { Tooltips } from './Tooltips'
import { FormChecks } from './FormChecks'
import { ThemeToggle } from './ThemeToggle'

// How often the top bar asks whether the core runs: the pace of the System
// page, so a service that stops shows on every screen within it.
const HEALTH_SECONDS = 30

const SCREENS: readonly { to: string; label: TextKey }[] = [
  { to: '/', label: 'common.nav.job' },
  { to: '/pool', label: 'common.nav.pool' },
  { to: '/shortlist', label: 'common.nav.shortlist' },
  { to: '/approvals', label: 'common.nav.approvals' },
  { to: '/interviews', label: 'common.nav.interviews' },
  { to: '/status', label: 'common.nav.status' },
]

// The menu item a path belongs to: the card of a candidate belongs to the
// shortlist it was opened from. -1 for a path that is in no menu item.
function activeIndex(pathname: string): number {
  if (pathname.startsWith('/candidate/')) {
    return SCREENS.findIndex((screen) => screen.to === '/shortlist')
  }
  return SCREENS.findIndex((screen) => screen.to === pathname)
}

// What the System item of the menu warns of: a core part of the system
// that is down (or an API that does not answer), else a violation the
// record check of the approvals found (read only with the key), else
// nothing. Asked at a fixed pace and again when the tab comes back into
// view; not while the tab is hidden. An optional service that is down
// (mail, traces) is not shown here: it stops nothing a person does
// (2026-12-04).
type Alert = 'down' | 'audit' | null

function useSystemAlert(api: Api, hasToken: boolean): Alert {
  const [down, setDown] = useState(false)
  const [broken, setBroken] = useState(false)
  useEffect(() => {
    let current = true
    const ask = () => {
      if (document.hidden) return
      api
        .readHealth()
        .then((health) => current && setDown(health.status === 'down'))
        .catch(() => current && setDown(true))
      if (!hasToken) {
        setBroken(false)
        return
      }
      // A check that cannot be read draws nothing: the health says why.
      api
        .readAudit()
        .then((audit) => current && setBroken(audit.violations > 0))
        .catch(() => current && setBroken(false))
    }
    const shown = () => {
      if (document.visibilityState === 'visible') ask()
    }
    ask()
    const timer = window.setInterval(ask, HEALTH_SECONDS * 1000)
    document.addEventListener('visibilitychange', shown)
    return () => {
      current = false
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', shown)
    }
  }, [api, hasToken])
  return down ? 'down' : broken ? 'audit' : null
}

export function Layout() {
  const { t, lang } = useI18n()
  const { pathname } = useLocation()
  const index = activeIndex(pathname)
  const list = useRef<HTMLElement>(null)
  const thumb = useRef<HTMLSpanElement>(null)
  const alert = useSystemAlert(useApi(), useAuth().hasToken)
  const { role } = useRole()

  // The green pill slides to the item of the screen. It is placed by hand on
  // the element, not through state: it follows the layout (a language with
  // longer words, a narrow window) and needs no new render to do it.
  useLayoutEffect(() => {
    const place = () => {
      const pill = thumb.current
      const link = list.current?.querySelectorAll<HTMLElement>('a.nav')[index]
      if (!pill) return
      if (!link) {
        pill.style.opacity = '0'
        return
      }
      pill.style.opacity = '1'
      pill.style.width = `${link.offsetWidth}px`
      pill.style.height = `${link.offsetHeight}px`
      pill.style.transform = `translate(${link.offsetLeft}px, ${link.offsetTop}px)`
      // On a phone the items stand in one row that scrolls: bring the
      // item of the screen into it. A row that fits does not move.
      const row = list.current
      if (row && row.scrollWidth > row.clientWidth) {
        const end = link.offsetLeft + link.offsetWidth
        if (end > row.scrollLeft + row.clientWidth) row.scrollLeft = end - row.clientWidth + 16
        else if (link.offsetLeft < row.scrollLeft) row.scrollLeft = Math.max(0, link.offsetLeft - 16)
      }
    }
    place()
    // The first placement is not animated; the pill moves only after it.
    const frame = requestAnimationFrame(() => thumb.current?.classList.add('ready'))
    let observer: ResizeObserver | undefined
    if (typeof ResizeObserver !== 'undefined' && list.current) {
      observer = new ResizeObserver(place)
      observer.observe(list.current)
    }
    void document.fonts?.ready.then(place)
    return () => {
      cancelAnimationFrame(frame)
      observer?.disconnect()
    }
    // The dot widens the System item; on a phone the row scrolls and keeps
    // its width, so the observer would not see it.
  }, [index, lang, alert, role])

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
        {role !== null && (
        <nav ref={list} aria-label={t('common.nav.label')} className="nav-list">
          <span ref={thumb} className="nav-thumb" aria-hidden="true" data-active={index} />
          {SCREENS.map((screen, position) => (
            <Link
              key={screen.to}
              to={screen.to}
              aria-current={position === index ? 'page' : undefined}
              className={position === index ? 'nav on' : 'nav'}
            >
              {t(screen.label)}
              {screen.to === '/status' && alert !== null && (
                <>
                  <span className="nav-alert" aria-hidden="true" />
                  <span className="visually-hidden">{t(alert === 'down' ? 'common.nav.statusDown' : 'common.nav.auditBad')}</span>
                </>
              )}
            </Link>
          ))}
        </nav>
        )}
        <div className="tools">
          <RoleSwitch />
          <ThemeToggle />
          <LanguageSwitch />
        </div>
      </header>
      <main id="main" className="page">
        {role === null ? <RoleChoice /> : <Outlet />}
      </main>
      <Tooltips />
      <FormChecks />
    </div>
  )
}
