import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { useI18n } from '../i18n/context'
import { CvText } from './CvText'
import { InfoTip } from './InfoTip'

// The window that shows what the agent reads of one CV: the text with the
// identity taken out, a line that says what that means, and a zoom for the
// long ones. It shows the text as the API holds it, line breaks included;
// it does not reflow it.
//
// It closes with its close button only (decided 2026-11-13): not with
// Escape and not with a click on the dimmed page, so a stray key or click
// does not lose the place in a long CV. While it is open the page behind
// it does not scroll; the text does.

// Sizes the zoom steps through, in percent of the normal text size.
export const ZOOM_STEPS = [60, 75, 90, 100, 125, 150, 175, 200] as const
const NORMAL = ZOOM_STEPS.indexOf(100)
const BASE_PX = 15
// Length of the closing animation in index.css (.backdrop.closing).
const CLOSE_MS = 200
const REDUCED_MOTION = '(prefers-reduced-motion: reduce)'
const FOCUSABLE = 'button, [href], [tabindex]:not([tabindex="-1"])'

export function CvDialog({
  pseudonym,
  content,
  onClose,
}: {
  pseudonym: string
  // null while the text is being read.
  content: string | null
  onClose: () => void
}) {
  const { t } = useI18n()
  const titleId = useId()
  const panel = useRef<HTMLElement | null>(null)
  const closeButton = useRef<HTMLButtonElement | null>(null)
  const timer = useRef<number | undefined>(undefined)
  const [step, setStep] = useState(NORMAL)
  const [closing, setClosing] = useState(false)
  const percent = ZOOM_STEPS[step]

  // Close with the closing animation, or at once when the person asked for
  // less motion (or the browser cannot tell: a test).
  const close = useCallback(() => {
    if (!(typeof window.matchMedia === 'function' && !window.matchMedia(REDUCED_MOTION).matches)) {
      onClose()
      return
    }
    setClosing(true)
    timer.current = window.setTimeout(onClose, CLOSE_MS)
  }, [onClose])

  useEffect(() => () => window.clearTimeout(timer.current), [])

  const zoom = useCallback((change: number) => {
    setStep((now) => Math.min(ZOOM_STEPS.length - 1, Math.max(0, now + change)))
  }, [])

  // Focus goes into the window and comes back to the button that opened it.
  useEffect(() => {
    const opener = document.activeElement
    closeButton.current?.focus()
    return () => {
      if (opener instanceof HTMLElement) opener.focus()
    }
  }, [])

  // The page behind stays where it is while the window is open.
  useEffect(() => {
    const before = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = before
    }
  }, [])

  // + - 0 zoom, Tab stays inside the window.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Tab' && panel.current) {
        const items = Array.from(panel.current.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
          (item) => !item.hasAttribute('disabled'),
        )
        if (items.length === 0) return
        const first = items[0]
        const last = items[items.length - 1]
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault()
          last.focus()
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault()
          first.focus()
        }
        return
      }
      // Ctrl and Cmd with + or - belong to the browser's own zoom.
      if (event.ctrlKey || event.metaKey || event.altKey) return
      if (event.key === '+' || event.key === '=') zoom(1)
      else if (event.key === '-') zoom(-1)
      else if (event.key === '0') setStep(NORMAL)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [zoom])

  return (
    <>
      <div className={closing ? 'backdrop closing' : 'backdrop'} />
      <section
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={
          closing
            ? 'card stack ask-panel expanded cv-dialog closing'
            : 'card stack ask-panel expanded cv-dialog'
        }
      >
        <div className="row between tip-anchor">
          <div className="title-row">
            <h2 id={titleId} className="h2">
              <span className="mono">{pseudonym}</span>
              {' · '}
              {t('pool.agent.title')}
            </h2>
            <InfoTip label={t('pool.agent.title')}>{t('pool.agent.hint')}</InfoTip>
          </div>
          <button
            type="button"
            ref={closeButton}
            className="icon-btn small"
            aria-label={t('pool.dialog.close')}
            data-tip={t('pool.dialog.close')}
            onClick={close}
          >
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </div>
        <div className="row zoom-bar">
          <button
            type="button"
            className="btn ghost small"
            aria-label={t('pool.zoom.out')}
            data-tip={t('pool.zoom.out')}
            disabled={step === 0}
            onClick={() => zoom(-1)}
          >
            −
          </button>
          <button
            type="button"
            className="btn ghost small zoom-value"
            aria-label={t('pool.zoom.reset')}
            data-tip={t('pool.zoom.reset')}
            disabled={step === NORMAL}
            onClick={() => setStep(NORMAL)}
          >
            {t('pool.zoom.value', { percent })}
          </button>
          <button
            type="button"
            className="btn ghost small"
            aria-label={t('pool.zoom.in')}
            data-tip={t('pool.zoom.in')}
            disabled={step === ZOOM_STEPS.length - 1}
            onClick={() => zoom(1)}
          >
            +
          </button>
        </div>
        {content === null ? (
          <p className="muted small">{t('common.loading')}</p>
        ) : (
          <pre
            className="content cv-content"
            translate="no"
            tabIndex={0}
            style={{ fontSize: `${(BASE_PX * percent) / 100}px` }}
          >
            <CvText text={content} />
          </pre>
        )}
      </section>
    </>
  )
}
