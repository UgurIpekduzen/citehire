import { useEffect, useRef, useState, type ReactNode } from 'react'

// A window over the page: the side panel that adds CVs, the small window
// that asks before an erasure and the card of an interview. The page behind is dimmed and does not
// scroll, Tab goes round inside the window, the focus goes in when it opens
// and back to what opened it when it closes. Escape and a click on the
// dimmed page close it only when `onClose` is given: a window busy with
// work (CVs being read, an erasure on its way) passes null and stays.
//
// The CV window (CvDialog) is not one of these: it closes with its button
// only, so a stray key does not lose the place in a long CV.

const FOCUSABLE =
  'button, [href], input, select, textarea, summary, [tabindex]:not([tabindex="-1"])'

export function Modal({
  labelledBy,
  onClose,
  variant,
  className = '',
  children,
}: {
  labelledBy: string
  onClose: (() => void) | null
  // 'side': a panel from the right edge (full screen on a phone);
  // 'small': a short question in the middle;
  // 'wide': a card with a form in the middle (an interview).
  variant: 'side' | 'small' | 'wide'
  // A class of the window's own, for a layout of its content.
  className?: string
  children: ReactNode
}) {
  const panel = useRef<HTMLElement | null>(null)
  // What had the focus before the window: taken at the first render, before
  // a box of the window can take the focus as it appears.
  const [opener] = useState(() => document.activeElement)
  // The latest close, read by the key handler without setting it up again.
  const close = useRef(onClose)
  useEffect(() => {
    close.current = onClose
  }, [onClose])

  useEffect(() => {
    // A box that took the focus as it appeared (autoFocus) keeps it.
    if (!panel.current?.contains(document.activeElement)) {
      const first = panel.current?.querySelector<HTMLElement>('[data-autofocus]')
      ;(first ?? panel.current)?.focus()
    }
    return () => {
      if (opener instanceof HTMLElement) opener.focus()
    }
  }, [opener])

  useEffect(() => {
    const before = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = before
    }
  }, [])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      // A window opened from this one (a question before a cancel) is on
      // top: the keys are its own.
      const windows = document.querySelectorAll('[role="dialog"][aria-modal="true"]')
      if (windows[windows.length - 1] !== panel.current) return
      if (event.key === 'Escape') {
        if (close.current) {
          event.preventDefault()
          close.current()
        }
        return
      }
      if (event.key !== 'Tab' || !panel.current) return
      const items = Array.from(panel.current.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
        (item) => !item.hasAttribute('disabled') && item.getAttribute('tabindex') !== '-1',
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
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <>
      <div
        className="backdrop"
        data-testid="backdrop"
        onClick={() => close.current?.()}
      />
      <section
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        className={`card stack ${variant === 'side' ? 'side-panel' : variant === 'small' ? 'small-dialog' : 'small-dialog wide-dialog'} ${className}`.trim()}
      >
        {children}
      </section>
    </>
  )
}
