import { useLayoutEffect, useRef } from 'react'
import { Link, Outlet, useLocation } from 'react-router'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { LanguageSwitch } from './LanguageSwitch'
import { PersonPicker } from './PersonPicker'
import { ThemeToggle } from './ThemeToggle'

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

export function Layout() {
  const { t, lang } = useI18n()
  const { pathname } = useLocation()
  const index = activeIndex(pathname)
  const list = useRef<HTMLElement>(null)
  const thumb = useRef<HTMLSpanElement>(null)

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
  }, [index, lang])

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
            </Link>
          ))}
        </nav>
        <div className="tools">
          <PersonPicker />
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
