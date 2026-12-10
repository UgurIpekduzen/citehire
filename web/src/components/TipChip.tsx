import type { ReactNode } from 'react'

// A chip that says what it means in a tip: the mouse shows it, and so does
// Tab, as the chip takes the keyboard's focus. The text is read out as the
// chip's description too. A touch screen does not show it (see Tooltips).
export function TipChip({
  kind,
  tip,
  children,
}: {
  kind: 'ok' | 'warn' | 'neutral' | 'reserve'
  tip: string
  children: ReactNode
}) {
  return (
    <span className={`chip ${kind}`} tabIndex={0} data-tip={tip} aria-description={tip}>
      {children}
    </span>
  )
}
