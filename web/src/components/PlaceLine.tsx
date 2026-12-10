import { useI18n } from '../i18n/context'
import { isAddress } from '../lib/place'
import { visible } from '../lib/visible'

// Where a meeting is: a typed place as text, an online address as a link
// that opens in a new tab. A room on our own server is not shown as a link:
// its address opens nothing without a token, and each person has their own
// link (the host's comes from the "open the room" button). `note` adds the
// line that says who runs the room, or with `closed` that the room is shut
// and its links open nothing any more. A link that is not a room of ours is the
// address of the public service an older invitation carries: it stays a link.
export function PlaceLine({
  place,
  ownServer = false,
  note = false,
  closed = false,
}: {
  place: string
  ownServer?: boolean
  note?: boolean
  closed?: boolean
}) {
  const { t } = useI18n()
  if (place === '') return null
  if (ownServer) {
    return (
      <>
        <span className="box-text">{t('approvals.time.online')}</span>
        {closed ? (
          <span className="muted small">{t('interviews.room.closed')}</span>
        ) : (
          note && <span className="muted small">{t('interviews.room.note')}</span>
        )}
      </>
    )
  }
  if (!isAddress(place)) {
    return (
      <span className="box-text" translate="no">
        {t('approvals.time.where', { place: visible(place) })}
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
    </>
  )
}
