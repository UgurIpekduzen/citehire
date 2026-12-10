import type { ReactNode } from 'react'

// A chip that says what it means in a tip: the mouse shows it, and so does
// Tab, as the chip takes the keyboard's focus. The text is read out as the
// chip's description too. A touch screen does not show it (see Tooltips).
export function TipChip({
  kind,
  tip,
  mono = false,
  children,
}: {
  kind: 'ok' | 'warn' | 'neutral' | 'reserve'
  tip: string
  mono?: boolean
  children: ReactNode
}) {
  return (
    <span className={mono ? `chip ${kind} mono` : `chip ${kind}`} tabIndex={0} data-tip={tip} aria-description={tip}>
      {children}
    </span>
  )
}
