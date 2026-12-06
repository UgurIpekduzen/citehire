import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useI18n, type I18n } from '../i18n/context'

// One message for a form the browser refuses to send, in the theme and the
// screen's language. The browser's own bubble ("Lütfen bu alanı doldurun")
// followed the browser's language, not the screen's, and was a system box
// the page could not style. The browser still decides what is wrong (the
// `required`, `min`, `max`, `step` and `pattern` of a field, and the reason a
// date or time box sets): here only the bubble is replaced.
//
// The first field that is wrong takes the focus and the message shows under
// it, tied to it (aria-describedby, aria-invalid) and read out (role=alert).
// It goes when the field changes, loses the focus or Escape is pressed.

// The gap between the field and the message, and the least distance from the
// window's edge.
const GAP = 6
const EDGE = 8

type Shown = { text: string; target: HTMLElement }
type Checked = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement
type Words = Pick<I18n, 't' | 'number'>

// The first field of a form that is wrong, in the order of the form.
function firstWrong(form: HTMLFormElement): Element | undefined {
  return [...form.elements].find((el) => (el as Checked).willValidate && !(el as Checked).validity.valid)
}

// The text for what is wrong with a field, in the screen's language. A
// reason the page set itself (a date box's) is already in it; a check this
// list does not know keeps the browser's text.
function reasonOf(field: Checked, { t, number }: Words) {
  const v = field.validity
  if (v.customError) return field.validationMessage
  if (v.valueMissing) return t('common.check.missing')
  if (v.badInput) return t('common.check.number')
  if (field instanceof HTMLInputElement) {
    if (v.rangeUnderflow) return t('common.check.min', { min: number(Number(field.min)) })
    if (v.rangeOverflow) return t('common.check.max', { max: number(Number(field.max)) })
    if (v.stepMismatch) return t('common.check.step', { step: number(Number(field.step)) })
    // A field may say in its own words what it expects (two letters).
    if (v.patternMismatch) return field.dataset.check ?? t('common.check.pattern')
  }
  return field.validationMessage
}

export function FormChecks() {
  const { t, number } = useI18n()
  const [shown, setShown] = useState<Shown | null>(null)
  const [place, setPlace] = useState<{ left: number; top: number; above: boolean } | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const id = useId()
  useEffect(() => {
    // A refused form fires one `invalid` for each wrong field; only the
    // first in the form's order is shown, as the browser did.
    function invalid(event: Event) {
      const field = event.target as Checked
      event.preventDefault()
      if (field.form && firstWrong(field.form) !== field) return
      field.focus()
      setShown({ text: reasonOf(field, { t, number }), target: field })
    }
    function key(event: KeyboardEvent) {
      if (event.key === 'Escape') setShown(null)
    }
    // `invalid` does not bubble: it is caught on its way down.
    document.addEventListener('invalid', invalid, true)
    document.addEventListener('keydown', key)
    return () => {
      document.removeEventListener('invalid', invalid, true)
      document.removeEventListener('keydown', key)
    }
  }, [t, number])

  // The field is marked and described by the message while it shows; the
  // message goes when the field changes or is left.
  useEffect(() => {
    if (!shown) return
    const target = shown.target
    const before = target.getAttribute('aria-describedby')
    target.setAttribute('aria-describedby', before ? `${before} ${id}` : id)
    target.setAttribute('aria-invalid', 'true')
    const hide = () => setShown(null)
    target.addEventListener('input', hide)
    target.addEventListener('change', hide)
    target.addEventListener('blur', hide)
    return () => {
      if (before) target.setAttribute('aria-describedby', before)
      else target.removeAttribute('aria-describedby')
      target.removeAttribute('aria-invalid')
      target.removeEventListener('input', hide)
      target.removeEventListener('change', hide)
      target.removeEventListener('blur', hide)
    }
  }, [shown, id])

  // Placed under the field at its start, above it when the window ends too
  // soon; placed again as the page scrolls, so it stays with its field.
  useLayoutEffect(() => {
    if (!shown) return
    function put() {
      if (!shown || !box.current) return
      const r = shown.target.getBoundingClientRect()
      const b = box.current.getBoundingClientRect()
      const above = r.bottom + GAP + b.height > window.innerHeight - EDGE && r.top - GAP - b.height >= EDGE
      const top = above ? r.top - GAP - b.height : r.bottom + GAP
      const left = Math.min(Math.max(r.left, EDGE), window.innerWidth - EDGE - b.width)
      setPlace({ left, top, above })
    }
    put()
    window.addEventListener('scroll', put, true)
    window.addEventListener('resize', put)
    return () => {
      window.removeEventListener('scroll', put, true)
      window.removeEventListener('resize', put)
      setPlace(null)
    }
  }, [shown])

  if (!shown) return null
  return createPortal(
    <div
      ref={box}
      id={id}
      role="alert"
      className={place?.above ? 'form-check above' : 'form-check'}
      style={place ? { left: place.left, top: place.top } : { visibility: 'hidden', left: 0, top: 0 }}
    >
      {shown.text}
    </div>,
    document.body,
  )
}
