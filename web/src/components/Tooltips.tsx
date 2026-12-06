import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

// One tip for the whole interface, in the theme: an element with a
// `data-tip` text shows it in a small box above it (below when there is no
// room) when a mouse rests on it or the keyboard brings focus to it. The
// browser's own tip (the `title` attribute) was a grey system box that
// came late, ignored the theme and never showed on a touch screen.
//
// While it shows, the element is described by the box (aria-describedby),
// the tooltip pattern of ARIA. What it does not do: show on a touch screen
// (a tap is a press there) or hold anything a person must read to act;
// such text stays on the page or in an (i).

// How long a mouse rests before the tip shows, so that passing over a row
// of chips does not flash a tip for each.
const DELAY_MS = 350
// The gap between the element and the box, and the least distance from the
// window's edge.
const GAP = 8
const EDGE = 8
// How soon after Tab a focus counts as the keyboard's.
const TAB_MS = 500

type Shown = { text: string; target: HTMLElement }

function tipOf(node: EventTarget | null): HTMLElement | null {
  return node instanceof Element ? node.closest<HTMLElement>('[data-tip]') : null
}

export function Tooltips() {
  const [shown, setShown] = useState<Shown | null>(null)
  const [place, setPlace] = useState<{ left: number; top: number } | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const id = useId()

  useEffect(() => {
    let timer: number | undefined
    function show(target: HTMLElement) {
      const text = target.dataset.tip
      if (text) setShown({ text, target })
    }
    function hide() {
      window.clearTimeout(timer)
      setShown(null)
    }
    function over(event: PointerEvent) {
      if (event.pointerType !== 'mouse') return
      const target = tipOf(event.target)
      if (!target) return
      window.clearTimeout(timer)
      timer = window.setTimeout(() => show(target), DELAY_MS)
    }
    function out(event: PointerEvent) {
      const target = tipOf(event.target)
      if (target && !target.contains(event.relatedTarget as Node | null)) hide()
    }
    // Only a focus that Tab gave shows the tip: a click focuses too, and so
    // does a window that puts the focus on its first button as it opens.
    let tabbedAt = 0
    function focusIn(event: FocusEvent) {
      const target = tipOf(event.target)
      if (target && Date.now() - tabbedAt < TAB_MS) show(target)
    }
    function key(event: KeyboardEvent) {
      if (event.key === 'Tab') tabbedAt = Date.now()
      if (event.key === 'Escape') hide()
    }
    document.addEventListener('pointerover', over)
    document.addEventListener('pointerout', out)
    document.addEventListener('pointerdown', hide)
    document.addEventListener('focusin', focusIn)
    document.addEventListener('focusout', hide)
    document.addEventListener('keydown', key)
    window.addEventListener('scroll', hide, true)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('pointerover', over)
      document.removeEventListener('pointerout', out)
      document.removeEventListener('pointerdown', hide)
      document.removeEventListener('focusin', focusIn)
      document.removeEventListener('focusout', hide)
      document.removeEventListener('keydown', key)
      window.removeEventListener('scroll', hide, true)
    }
  }, [])

  // The element is described by the box while it shows; a description it had
  // of its own is put back after.
  useEffect(() => {
    if (!shown) return
    const before = shown.target.getAttribute('aria-describedby')
    shown.target.setAttribute('aria-describedby', before ? `${before} ${id}` : id)
    return () => {
      if (before) shown.target.setAttribute('aria-describedby', before)
      else shown.target.removeAttribute('aria-describedby')
    }
  }, [shown, id])

  // Placed once drawn, as its size decides where it fits: centred above the
  // element, below it when the top of the window is too near, kept inside
  // the window at the sides.
  useLayoutEffect(() => {
    if (!shown || !box.current) {
      setPlace(null)
      return
    }
    const r = shown.target.getBoundingClientRect()
    const b = box.current.getBoundingClientRect()
    let top = r.top - GAP - b.height
    if (top < EDGE) top = r.bottom + GAP
    const left = Math.min(Math.max(r.left + r.width / 2 - b.width / 2, EDGE), window.innerWidth - EDGE - b.width)
    setPlace({ left, top })
  }, [shown])

  if (!shown) return null
  return createPortal(
    <div
      ref={box}
      id={id}
      role="tooltip"
      className="tooltip"
      style={place ? { left: place.left, top: place.top } : { visibility: 'hidden', left: 0, top: 0 }}
    >
      {shown.text}
    </div>,
    document.body,
  )
}
