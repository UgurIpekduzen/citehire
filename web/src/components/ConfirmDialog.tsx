// The window that asks before something is done that cannot simply be taken
// back, or that takes long: it says what happens, and the focus starts on the
// way out. The windows that also ask for a name or a note (erasure, reserve
// list) are their own components.
import { useId } from 'react'
import { Modal } from './Modal'

export function ConfirmDialog({
  title,
  text,
  confirm,
  cancel,
  tone = 'danger',
  busy = false,
  onConfirm,
  onClose,
}: {
  title: string
  text: string
  confirm: string
  cancel: string
  // 'danger' for something that removes, 'primary' for something that adds.
  tone?: 'danger' | 'primary'
  busy?: boolean
  onConfirm: () => void
  onClose: () => void
}) {
  const titleId = useId()
  return (
    <Modal labelledBy={titleId} onClose={busy ? null : onClose} variant="small">
      <h2 id={titleId} className="h2">
        {title}
      </h2>
      <p className="small">{text}</p>
      <div className="row end">
        <button type="button" className="btn ghost compact" data-autofocus disabled={busy} onClick={onClose}>
          {cancel}
        </button>
        <button type="button" className={`btn ${tone} compact`} disabled={busy} onClick={onConfirm}>
          {confirm}
        </button>
      </div>
    </Modal>
  )
}
