// The window that shows the whole e-mail of an approval request: its
// subject, its text and the attachment, as the preview of the server gives
// them. It shows the letter only; it decides nothing and holds no identity
// (the preview has the candidate's name as a placeholder).
//
// Unlike the CV window it closes with Escape and with a click on the dimmed
// page too: a letter is short and has no place to lose. While it is open
// the page behind does not scroll; the text does.
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { useI18n } from '../i18n/context'

// Length of the closing animation in index.css (.backdrop.closing).
const CLOSE_MS = 200
const REDUCED_MOTION = '(prefers-reduced-motion: reduce)'
const FOCUSABLE = 'button, [href], [tabindex]:not([tabindex="-1"])'

/** Shows the whole letter of an approval request in a window. */
export function LetterDialog({
  title,
  subject,
  body,
  attachment,
  language,
  onClose,
}: {
  // The label of the preview box: an invitation or a change.
  title: string
  // The subject line as shown in the box ("Subject: ...").
  subject: string
  body: string
  attachment: string
  // The language the letter is written in, for the reader's tools.
  language: string
  onClose: () => void
}) {
  const { t } = useI18n()
  const titleId = useId()
  const panel = useRef<HTMLElement | null>(null)
  const closeButton = useRef<HTMLButtonElement | null>(null)
  const timer = useRef<number | undefined>(undefined)
  const [closing, setClosing] = useState(false)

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

  // Focus goes into the window and comes back to what opened it.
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

  // Escape closes, Tab stays inside the window.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        close()
        return
      }
      if (event.key !== 'Tab' || !panel.current) return
      const items = Array.from(panel.current.querySelectorAll<HTMLElement>(FOCUSABLE))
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
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [close])

  return (
    <>
      <div className={closing ? 'backdrop closing' : 'backdrop'} onClick={close} />
      <section
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className={
          closing
            ? 'card stack ask-panel expanded letter-dialog closing'
            : 'card stack ask-panel expanded letter-dialog'
        }
      >
        <div className="row between">
          <div className="stack tight">
            <span id={titleId} className="box-label">
              {title}
            </span>
            <strong className="box-text">{subject}</strong>
          </div>
          <button
            type="button"
            ref={closeButton}
            className="icon-btn small"
            aria-label={t('approvals.preview.close')}
            data-tip={t('approvals.preview.close')}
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
        <p className="letter" lang={language} tabIndex={0}>
          {body}
        </p>
        <span className="chip neutral self-start">{attachment}</span>
      </section>
    </>
  )
}
