import { useI18n } from '../i18n/context'
import { useTheme } from '../theme/context'

const ICONS = {
  light: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </>
  ),
  dark: <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />,
} as const

// The icon shows the theme the page is in (sun: light, moon: dark); the
// name says what a click does.
export function ThemeToggle() {
  const { theme, toggle } = useTheme()
  const { t } = useI18n()
  const action = t(theme === 'dark' ? 'common.theme.toLight' : 'common.theme.toDark')
  return (
    <button
      type="button"
      className="icon-btn"
      onClick={toggle}
      aria-label={action}
      data-tip={action}
    >
      <svg
        aria-hidden="true"
        width="18"
        height="18"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {ICONS[theme]}
      </svg>
    </button>
  )
}
