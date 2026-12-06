import { useI18n } from '../i18n/context'

// The choice of an online meeting in the proposal and the move form: one
// checkbox and the line that says what it does. It sits under the fields,
// not among them: a checkbox is not a field of the grid. With no meeting
// server set (`available` false) the box is off and cannot be ticked, and
// the line says why: a place can still be typed.
export function OnlineChoice({
  checked,
  onChange,
  available = true,
}: {
  checked: boolean
  onChange: (online: boolean) => void
  available?: boolean
}) {
  const { t } = useI18n()
  return (
    <div className="stack tight">
      <label className="row check-line">
        <input
          type="checkbox"
          checked={available && checked}
          disabled={!available}
          onChange={(event) => onChange(event.target.checked)}
        />
        <span>{t('approvals.new.online')}</span>
      </label>
      <p className="muted small">{t(available ? 'approvals.new.onlineHint' : 'approvals.new.onlineOff')}</p>
    </div>
  )
}
