import { useEffect, useRef, useState } from 'react'
import type { Api } from '../api/client'
import { useI18n } from '../i18n/context'
import { localInput } from '../lib/week'

type Found = { kind: 'time'; iso: string } | { kind: 'none' } | { kind: 'failed' } | null

// Asks the server for the free time nearest to the one in a form: inside the
// working hours, clear of the lunch break, the holidays and the other
// interviews, before or after the wanted time. It only suggests; the person
// takes it with one click. It also asks by itself after a refusal (`retry`
// counts the refusals), so the way out is already on the screen.
export function SlotSuggestion({
  api,
  start,
  minutes,
  interviewId,
  minDays,
  retry,
  onUse,
}: {
  api: Api
  // The wanted start, as the datetime-local field holds it.
  start: string
  minutes: number
  interviewId?: number
  // Nothing earlier than this many days from now (a new invitation).
  minDays?: number
  retry: number
  onUse: (local: string) => void
}) {
  const { t, lang, number } = useI18n()
  const [found, setFound] = useState<Found>(null)
  const [busy, setBusy] = useState(false)
  const latest = useRef({ start, minutes })
  latest.current = { start, minutes }

  async function ask() {
    const wanted = new Date(latest.current.start)
    if (Number.isNaN(wanted.getTime())) return
    setBusy(true)
    try {
      const answer = await api.suggestSlot({
        starts_at: wanted.toISOString(),
        minutes: latest.current.minutes,
        ...(interviewId !== undefined ? { interview_id: interviewId } : {}),
        ...(minDays ? { min_days: minDays } : {}),
      })
      setFound(answer.starts_at ? { kind: 'time', iso: answer.starts_at } : { kind: 'none' })
    } catch {
      setFound({ kind: 'failed' })
    } finally {
      setBusy(false)
    }
  }

  // After a refusal the form asks by itself (not on the first render).
  useEffect(() => {
    if (retry > 0) void ask()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [retry])

  const day = new Intl.DateTimeFormat(lang, { weekday: 'long', day: 'numeric', month: 'long' })
  const clock = new Intl.DateTimeFormat(lang, { hour: 'numeric', hourCycle: 'h23', minute: '2-digit' })

  return (
    <div className="stack" aria-live="polite">
      <div className="row">
        <button type="button" className="btn ghost compact" disabled={busy} onClick={() => void ask()}>
          {busy ? t('common.suggest.busy') : t('common.suggest.find')}
        </button>
        {found?.kind === 'time' && (
          <>
            <span>
              {t('common.suggest.found', {
                day: day.format(new Date(found.iso)),
                from: clock.format(new Date(found.iso)),
                to: clock.format(new Date(new Date(found.iso).getTime() + minutes * 60_000)),
                length: number(minutes),
              })}
            </span>
            <button type="button" className="btn primary compact" onClick={() => onUse(localInput(found.iso))}>
              {t('common.suggest.use')}
            </button>
          </>
        )}
        {found?.kind === 'none' && <span className="muted">{t('common.suggest.none')}</span>}
        {found?.kind === 'failed' && <span className="muted">{t('common.suggest.failed')}</span>}
      </div>
    </div>
  )
}
