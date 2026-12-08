import { useEffect, useId, useRef, useState, type PointerEvent, type ReactNode } from 'react'
import { useI18n } from '../i18n/context'

// A small (i) button that opens a note beside what it explains. A mouse
// over it shows the note; a click, a tap or Enter/Space keeps it open and
// Escape, a click elsewhere or the button again close it, so it works
// without a mouse and on a touch screen (a hover-only tip would not). Only a
// mouse pointer opens it on hover: a tap sends a pointer too, and the click
// that follows would otherwise close what the tap just opened. Facts the
// person needs stay on the page; the tip holds the explanation of them.
export function InfoTip({
  label,
  title,
  children,
}: {
  label: string
  // A heading over the note, for a note of more than one point.
  title?: string
  children: ReactNode
}) {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const [hover, setHover] = useState(false)
  const shown = open || hover
  const root = useRef<HTMLSpanElement>(null)
  const id = useId()

  useEffect(() => {
    if (!shown) return
    function away(event: MouseEvent) {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false)
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        // A window around the note listens further out: this press is the
        // note's, so a panel with work in it does not close with it.
        event.stopPropagation()
        setOpen(false)
        setHover(false)
      }
    }
    document.addEventListener('mousedown', away)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('mousedown', away)
      document.removeEventListener('keydown', escape)
    }
  }, [shown])

  function enter(event: PointerEvent) {
    if (event.pointerType === 'mouse') setHover(true)
  }

  // A click on a note shown by the mouse keeps it open; a click on a note
  // kept open closes it until the mouse comes back.
  function toggle() {
    if (open) {
      setOpen(false)
      setHover(false)
    } else {
      setOpen(true)
    }
  }

  return (
    <span className="info-tip" ref={root} onPointerEnter={enter} onPointerLeave={() => setHover(false)}>
      <button
        type="button"
        className="info-button"
        aria-expanded={shown}
        aria-controls={id}
        aria-label={t('common.info.label', { what: label })}
        onClick={toggle}
      >
        <span aria-hidden="true">{'i'}</span>
      </button>
      {shown && (
        <span id={id} role="note" className="info-note">
          {title && <strong className="info-title">{title}</strong>}
          {children}
        </span>
      )}
    </span>
  )
}
