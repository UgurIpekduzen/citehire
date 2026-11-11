import { useEffect, useState } from 'react'
import { useI18n } from '../i18n/context'

// The wait of a long model call. The API answers once, when it is done, so
// the real progress is not known: the bar only moves to show the page has
// not hung, and the seconds are the time that really passed.
export function Waiting({ message }: { message: string }) {
  const { t } = useI18n()
  const [seconds, setSeconds] = useState(0)

  useEffect(() => {
    const started = Date.now()
    const timer = window.setInterval(() => {
      setSeconds(Math.floor((Date.now() - started) / 1000))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [])

  return (
    <div className="waiting">
      <p className="muted" role="status">
        {message}
      </p>
      <div className="waiting-track" aria-hidden="true">
        <div className="waiting-bar" />
      </div>
      <p className="waiting-time mono" aria-hidden="true">
        {t('common.waiting.elapsed', { seconds })}
      </p>
    </div>
  )
}
