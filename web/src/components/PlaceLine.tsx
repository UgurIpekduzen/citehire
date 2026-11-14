import { useI18n } from '../i18n/context'
import { isAddress } from '../lib/place'

// Where a meeting is: a typed place as text, an online address as a link
// that opens in a new tab. `note` adds the line that says who has to sign
// in to open the room (shown where the meeting is still on).
export function PlaceLine({ place, note = false }: { place: string; note?: boolean }) {
  const { t } = useI18n()
  if (place === '') return null
  if (!isAddress(place)) {
    return (
      <span className="box-text" translate="no">
        {t('approvals.time.where', { place })}
      </span>
    )
  }
  return (
    <>
      <span className="box-text place-link" translate="no">
        {t('approvals.time.online')}
        {': '}
        <a href={place} target="_blank" rel="noopener noreferrer">
          {place}
        </a>
      </span>
      {note && <span className="muted small">{t('approvals.online.note')}</span>}
    </>
  )
}
