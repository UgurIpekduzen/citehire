// A small box that opens beside what was clicked (a meeting or a day's name
// in the calendar), the way a calendar shows an event: what it is at a
// glance, with its few actions. It is a dialog that does not block the page:
// Escape or a click elsewhere closes it, and focus goes back to what opened
// it. On a narrow screen it is a sheet at the bottom instead, since a box
// beside a narrow column would cover the column or fall off the screen.
//
// What it does not do: hold a long form. A change that needs one (a new
// time) opens the full card on the page.
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'

// Below this width the box is a bottom sheet (the phone layout of the app).
const NARROW = '(max-width: 720px)'
// The box's width and its distance from what it is beside and from the edge.
const WIDTH = 360
const GAP = 12
const EDGE = 8

type Place = { left: number; top: number } | null

// Where the box goes: right of the anchor, left when there is no room, and
// moved up so it does not run off the bottom of the window. Page coordinates,
// as the box is placed in the page's body.
function placeBeside(anchor: HTMLElement, box: HTMLElement): Place {
  const r = anchor.getBoundingClientRect()
  let left = r.right + GAP
  if (left + WIDTH > window.innerWidth - EDGE) left = r.left - WIDTH - GAP
  left = Math.max(left, EDGE)
  let top = r.top - 20
  const height = box.offsetHeight
  if (top + height > window.innerHeight - EDGE) top = window.innerHeight - EDGE - height
  top = Math.max(top, EDGE)
  return { left: left + window.scrollX, top: top + window.scrollY }
}

function isNarrow(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia(NARROW).matches
}

export function Popover({
  anchor,
  label,
  onClose,
  children,
}: {
  // What the box is beside; it closes when that leaves the page.
  anchor: HTMLElement | null
  label: string
  onClose: () => void
  children: ReactNode
}) {
  const box = useRef<HTMLDivElement>(null)
  const [place, setPlace] = useState<Place>(null)
  const [narrow, setNarrow] = useState(isNarrow)

  // Placed after the box is drawn, as its height decides how far up it goes;
  // again when the window changes size or the page scrolls.
  useLayoutEffect(() => {
    function update() {
      setNarrow(isNarrow())
      if (box.current && anchor?.isConnected) setPlace(placeBeside(anchor, box.current))
    }
    update()
    window.addEventListener('resize', update)
    window.addEventListener('scroll', update, true)
    return () => {
      window.removeEventListener('resize', update)
      window.removeEventListener('scroll', update, true)
    }
  }, [anchor])

  // Focus moves into the box so a keyboard can reach its actions, and goes
  // back to what opened it when the box closes.
  useEffect(() => {
    box.current?.focus()
    return () => {
      if (anchor?.isConnected) anchor.focus()
    }
  }, [anchor])

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose()
    }
    // A press on the anchor is left to the anchor: it opens or closes the
    // box itself, and closing here first would open it again at once.
    function onPress(event: PointerEvent) {
      const target = event.target as Node
      if (box.current?.contains(target) || anchor?.contains(target)) return
      onClose()
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onPress)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onPress)
    }
  }, [anchor, onClose])

  // Hidden for the moment before it is placed, so it does not flash at the
  // top of the page.
  return createPortal(
    <div
      ref={box}
      className={narrow ? 'popover sheet' : 'popover'}
      role="dialog"
      aria-label={label}
      tabIndex={-1}
      style={narrow ? undefined : place === null ? { visibility: 'hidden' } : { left: place.left, top: place.top }}
    >
      {children}
    </div>,
    document.body,
  )
}
