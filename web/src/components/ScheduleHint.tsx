import { useState } from 'react'
import type { Schedule } from '../api/client'
import { useI18n } from '../i18n/context'
import { offsetText } from '../lib/week'

// Says in which hours an interview may be planned, and warns when the
// browser's clock is in another zone than the server's (the server's rule is
// the one that counts, and it reads the time as the server's local time).
export function ScheduleHint({ schedule }: { schedule: Schedule | null }) {
  const { t } = useI18n()
  // Read once: the zone of the browser does not change while the screen is open.
  const [browser] = useState(() => -new Date().getTimezoneOffset())
  if (!schedule) return null
  return (
    <>
      <p className="muted small">
        {t('common.schedule.hint', {
          from: schedule.work_start,
          to: schedule.work_end,
          lunchFrom: schedule.lunch_start,
          lunchTo: schedule.lunch_end,
          offset: schedule.offset,
        })}{' '}
        {t('common.schedule.days')}
      </p>
      {browser !== schedule.offset_minutes && (
        <p className="notice bad" role="status">
          {t('common.schedule.zoneDiffers', { browser: offsetText(browser), server: schedule.offset })}
        </p>
      )}
    </>
  )
}
