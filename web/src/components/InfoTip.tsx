import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { useI18n } from '../i18n/context'

// A small (i) button that opens a note beside what it explains. A click, a
// tap or Enter/Space opens it and Escape, a click elsewhere or the button
// again close it, so it works without a mouse and on a touch screen (a
// hover-only tip would not). Facts the person needs stay on the page; the
// tip holds the explanation of them.
export function InfoTip({ label, children }: { label: string; children: ReactNode }) {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLSpanElement>(null)
  const id = useId()

  useEffect(() => {
    if (!open) return
    function away(event: MouseEvent) {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false)
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', away)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('mousedown', away)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  return (
    <span className="info-tip" ref={root}>
      <button
        type="button"
        className="info-button"
        aria-expanded={open}
        aria-controls={id}
        aria-label={t('common.info.label', { what: label })}
        onClick={() => setOpen((value) => !value)}
      >
        <span aria-hidden="true">{'i'}</span>
      </button>
      {open && (
        <span id={id} role="note" className="info-note">
          {children}
        </span>
      )}
    </span>
  )
}
