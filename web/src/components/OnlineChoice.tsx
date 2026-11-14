import { useI18n } from '../i18n/context'

// The choice of an online meeting in the proposal and the move form: one
// checkbox and the line that says what it does. It sits under the fields,
// not among them: a checkbox is not a field of the grid.
export function OnlineChoice({
  checked,
  onChange,
}: {
  checked: boolean
  onChange: (online: boolean) => void
}) {
  const { t } = useI18n()
  return (
    <div className="stack tight">
      <label className="row">
        <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
        <span>{t('approvals.new.online')}</span>
      </label>
      <p className="muted small">{t('approvals.new.onlineHint')}</p>
    </div>
  )
}
