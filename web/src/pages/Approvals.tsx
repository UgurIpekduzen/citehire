// The approval queue: every interview proposal, its changes and what became
// of them. A list on the left, grouped by what is still to be done, and the
// request picked on the right, with its letter and the decision. The page
// is as tall as the window; only the list and the request scroll. The
// request picked is kept in the address (`?request=`), so a reload or a
// link opens it again. On a phone the list and the request take turns.
// Nothing here shows a candidate's identity.
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { useSearchParams } from 'react-router'
import {
  ApiError,
  type Api,
  type Approval,
  type AuditSummary,
  type CvSummary,
} from '../api/client'
import { AuditPanel } from '../components/AuditPanel'
import { ProposalPanel } from '../components/ProposalPanel'
import { RequestCard } from '../components/RequestCard'
import { TokenGate } from '../components/TokenGate'
import { useAuth } from '../auth/context'
import { useTeam } from '../team/context'
import { useApi } from '../api/context'
import { useSchedule } from '../api/useSchedule'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { shownDetail } from '../lib/detail'
import { latestEvents } from '../lib/events'
import { INTERVIEW_KINDS } from '../lib/interviewKinds'
import { cancelledAt, counts, firstFilter, grouped, KEEP_CANCELLED_DAYS, listed, stepsOf, type Filter } from '../lib/queue'

// The keys that move the selection in the list, and where they move it.
const MOVES: Record<string, (at: number, last: number) => number> = {
  ArrowDown: (at, last) => Math.min(at + 1, last),
  ArrowUp: (at) => Math.max(at - 1, 0),
  Home: () => 0,
  End: (_at, last) => last,
}

function ListItem({
  approval,
  cancelled,
  selected,
  focusable,
  onPick,
}: {
  approval: Approval
  // Its interview was cancelled afterwards (the cancel itself says so
  // already).
  cancelled: boolean
  selected: boolean
  // The one item the Tab key reaches; the arrows move from there.
  focusable: boolean
  onPick: () => void
}) {
  const { t, lang } = useI18n()
  const start = new Date(approval.starts_at)
  const end = new Date(start.getTime() + approval.minutes * 60_000)
  const day = new Intl.DateTimeFormat(lang, { weekday: 'short', day: 'numeric', month: 'short' })
  const clock = new Intl.DateTimeFormat(lang, { hour: '2-digit', minute: '2-digit' })
  const stamp = new Intl.DateTimeFormat(lang, { dateStyle: 'short', timeStyle: 'short' })
  const reason = INTERVIEW_KINDS.find(([code]) => code === approval.reason)
  const kind =
    approval.action === 'reschedule'
      ? t('approvals.kind.reschedule')
      : approval.action === 'cancel'
        ? t('approvals.kind.cancel')
        : reason
          ? t(`approvals.reason.${reason[1]}` as TextKey)
          : null
  // The list says only that a meeting is online: its address is long and
  // the request shows it.
  const place =
    approval.action === 'cancel'
      ? null
      : approval.own_server || approval.location.startsWith('http')
        ? t('approvals.time.online')
        : approval.location || null
  const asked = t('approvals.list.asked', {
    who: approval.requested_by,
    when: stamp.format(new Date(approval.requested_at)),
  })

  return (
    <button
      type="button"
      className="queue-item"
      data-request={approval.id}
      aria-current={selected ? 'true' : undefined}
      tabIndex={focusable ? 0 : -1}
      onClick={onPick}
    >
      <span className="row between nowrap-row">
        <span className="mono strong">{approval.pseudonym}</span>
        {kind && <span className="chip neutral">{kind}</span>}
      </span>
      <span className="small">
        {day.format(start)} · {t('approvals.time.value', { from: clock.format(start), to: clock.format(end) })}
      </span>
      <span className="muted small">{place ? `${place} · ${asked}` : asked}</span>
      {cancelled && <span className="chip bad self-start">{t('approvals.list.cancelled')}</span>}
    </button>
  )
}

export function Approvals({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const [schedule] = useSchedule(api)
  const { t, number } = useI18n()
  const { hasToken, forget } = useAuth()
  const [params, setParams] = useSearchParams()
  const [approvals, setApprovals] = useState<Approval[] | null>(null)
  const [audit, setAudit] = useState<AuditSummary | null>(null)
  // The moment the page opened: what the list leaves out is decided once,
  // not anew at every render.
  const [now] = useState(() => Date.now())
  const [pool, setPool] = useState<CvSummary[]>([])
  const { me } = useTeam()
  const approver = me?.name ?? ''
  const [busyId, setBusyId] = useState<number | null>(null)
  const [notice, setNotice] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const [gateMessage, setGateMessage] = useState<TextKey | null>(null)
  const [formOpen, setFormOpen] = useState(params.has('candidate'))
  const [auditOpen, setAuditOpen] = useState(false)
  // The filter a person picked; null: the one the queue opens on.
  const [chosen, setChosen] = useState<Filter | null>(null)
  const [query, setQuery] = useState('')
  // The request a line of the audit log led to.
  const [flash, setFlash] = useState<number | null>(null)
  // The request picked. The address keeps a copy for a reload or a link;
  // the page reads its own, as the router applies a new address after the
  // render that follows a click (the list would show another request for a
  // moment).
  const [picked, setPicked] = useState<number | null>(() => {
    const id = Number(params.get('request'))
    return Number.isInteger(id) && id > 0 ? id : null
  })

  // Once the panel is gone, the request picked takes the focus (after the
  // panel has given it back to its button) and is lit for a moment; its
  // line in the list scrolls into sight.
  useEffect(() => {
    if (flash === null || auditOpen) return
    // The pane is already at the top of the request: the focus does not
    // scroll it under its own edge.
    document.getElementById(`request-${flash}`)?.focus({ preventScroll: true })
    document.querySelector(`[data-request="${flash}"]`)?.scrollIntoView?.({ block: 'nearest' })
    const timer = window.setTimeout(() => setFlash(null), 2000)
    return () => window.clearTimeout(timer)
  }, [flash, auditOpen])

  // The text of a failure, or null when the key is gone and the page shows
  // the key box again.
  const explain = useCallback(
    (error: unknown, key: 'approvals.failed.action' | 'approvals.failed.send' = 'approvals.failed.action') => {
      if (error instanceof ApiError && error.status === 401) {
        forget()
        setGateMessage('approvals.token.rejected')
        return null
      }
      if (error instanceof ApiError && error.status === 503) {
        forget()
        setGateMessage('approvals.token.off')
        return null
      }
      if (error instanceof ApiError && error.unreachable) return t('common.error.network')
      const detail = error instanceof Error ? error.message : String(error)
      return t(key, { detail: shownDetail(detail, t) })
    },
    [forget, t],
  )

  const failed = useCallback(
    (error: unknown, key?: 'approvals.failed.action' | 'approvals.failed.send') => {
      const text = explain(error, key)
      if (text !== null) setNotice({ kind: 'error', text })
    },
    [explain],
  )

  const reload = useCallback(async () => {
    const [list, summary] = await Promise.all([api.listApprovals(), api.readAudit()])
    setApprovals(list)
    setAudit(summary)
  }, [api])

  useEffect(() => {
    if (!hasToken) return
    let current = true
    Promise.all([api.listApprovals(), api.readAudit(), api.listCvs()])
      .then(([list, summary, cvs]) => {
        if (!current) return
        setApprovals(list)
        setAudit(summary)
        setPool(cvs)
        setGateMessage(null)
      })
      .catch((error: unknown) => {
        if (!current) return
        setApprovals([])
        failed(error)
      })
    return () => {
      current = false
    }
  }, [api, hasToken, failed])

  // Pick a request: kept in the address, without a step in the history.
  const select = useCallback(
    (id: number | null) => {
      setPicked(id)
      setParams(
        (was) => {
          const next = new URLSearchParams(was)
          if (id === null) next.delete('request')
          else next.set('request', String(id))
          next.delete('candidate')
          return next
        },
        { replace: true },
      )
    },
    [setParams],
  )

  async function approve(approval: Approval) {
    const who = approver.trim()
    if (who === '') {
      setNotice({ kind: 'error', text: t('approvals.noName') })
      return
    }
    // The request stays on screen when it leaves the filter of the list.
    select(approval.id)
    setBusyId(approval.id)
    setNotice(null)
    try {
      await api.decide(approval.id, true, who, '')
    } catch (error) {
      failed(error)
      setBusyId(null)
      return
    }
    await send(approval)
  }

  async function send(approval: Approval) {
    select(approval.id)
    setBusyId(approval.id)
    setNotice(null)
    try {
      await api.sendInvitation(approval.id)
    } catch (error) {
      failed(error, 'approvals.failed.send')
    } finally {
      setBusyId(null)
    }
    try {
      await reload()
    } catch (error) {
      failed(error)
    }
  }

  async function reject(approval: Approval) {
    const who = approver.trim()
    if (who === '') {
      setNotice({ kind: 'error', text: t('approvals.noName') })
      return
    }
    select(approval.id)
    setBusyId(approval.id)
    setNotice(null)
    try {
      await api.decide(approval.id, false, who, '')
      await reload()
    } catch (error) {
      failed(error)
    } finally {
      setBusyId(null)
    }
  }

  async function added(made: Approval) {
    try {
      await reload()
    } catch (error) {
      failed(error)
    }
    setFormOpen(false)
    setChosen(null)
    setQuery('')
    select(made.id)
    setNotice({ kind: 'ok', text: t('approvals.new.done', { pseudonym: made.pseudonym }) })
  }

  const list = approvals ?? []
  // The requests the list shows: an interview cancelled long ago is left
  // out (lib/queue.ts says how long). Its records stay: the audit panel
  // and a link still reach them.
  const shown = listed(list, now)
  const hidden = list.length - shown.length
  // Every step of every request: the audit panel searches them.
  const events = latestEvents(list, Infinity)
  const sentCount = list.filter((a) => a.sent && a.action === 'invitation').length
  const count = counts(shown)
  const filter = chosen ?? firstFilter(shown)
  const groups = grouped(shown, filter, query)
  const flat = groups.flatMap((group) => group.items)
  // The request picked, even when the filter no longer lists it (one just
  // decided); else the first of the list. A new filter or search drops the
  // pick, so the request open is always one the list shows then.
  const wanted = list.find((a) => a.id === picked)
  const selected = wanted ?? flat[0] ?? null
  const reachable = flat.some((a) => a.id === selected?.id) ? selected?.id : flat[0]?.id

  // Another request starts at its top, not where the last one was left.
  const detailPane = useRef<HTMLElement | null>(null)
  const shownId = selected?.id
  useEffect(() => {
    detailPane.current?.scrollTo?.({ top: 0 })
  }, [shownId])

  function onListKey(event: KeyboardEvent<HTMLDivElement>) {
    const move = MOVES[event.key]
    if (move === undefined || flat.length === 0) return
    event.preventDefault()
    const at = flat.findIndex((a) => a.id === selected?.id)
    const next = flat[at === -1 ? 0 : move(at, flat.length - 1)]
    select(next.id)
    document.querySelector<HTMLElement>(`[data-request="${next.id}"]`)?.focus()
  }

  const filters: Filter[] = [
    'pending',
    // A request approved and not sent is rare: its filter shows only then.
    ...(count.approved > 0 || filter === 'approved' ? (['approved'] as const) : []),
    'sent',
    'rejected',
    'all',
  ]

  return (
    <div className="pool-page approvals-page">
      <div className="page-head">
        <div className="page-title">
          <h1 className="h1">{t('approvals.title')}</h1>
          <p className="lead">{t('approvals.intro')}</p>
        </div>
        {hasToken && (
          <div className="row">
            <button type="button" className="btn ghost" onClick={() => setFormOpen(true)}>
              {t('approvals.new.open')}
            </button>
            <button type="button" className="btn ghost" onClick={() => setAuditOpen(true)}>
              {t('approvals.audit.open')}
              {audit !== null && audit.violations > 0 && (
                <span className="chip bad">
                  {t('approvals.audit.badge', { count: number(audit.violations) })}
                </span>
              )}
            </button>
          </div>
        )}
      </div>

      {!hasToken ? (
        <TokenGate message={gateMessage} />
      ) : (
        <>
          <p className="who-line small">
            {me === null ? (
              <span className="notice bad small">{t('approvals.noName')}</span>
            ) : (
              <span>{t('approvals.who.as', { name: me.name, role: me.role })}</span>
            )}
            <button type="button" className="link small" onClick={forget}>
              {t('approvals.token.forget')}
            </button>
          </p>

          <div role="status" aria-live="polite" className="pool-notices">
            {notice && <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'}>{notice.text}</p>}
          </div>

          {approvals === null ? (
            <p className="muted" role="status">
              {t('approvals.loading')}
            </p>
          ) : list.length === 0 ? (
            <p className="card muted">{t('approvals.empty')}</p>
          ) : (
            <div className="queue-split" data-chosen={wanted !== undefined ? 'true' : undefined}>
              <section className="card queue-list" aria-label={t('approvals.list.title')}>
                <div className="queue-filters" role="group" aria-label={t('approvals.filter.label')}>
                  {filters.map((key) => (
                    <button
                      key={key}
                      type="button"
                      className="queue-filter"
                      aria-pressed={filter === key}
                      onClick={() => {
                        setChosen(key)
                        select(null)
                      }}
                    >
                      {t(`approvals.filter.${key}` as TextKey)}{' '}
                      <span className="queue-count">{number(key === 'all' ? shown.length : count[key])}</span>
                    </button>
                  ))}
                </div>
                <input
                  type="search"
                  className="text-input pool-search queue-search"
                  aria-label={t('approvals.list.search')}
                  placeholder={t('approvals.audit.placeholder')}
                  value={query}
                  onChange={(event) => {
                    setQuery(event.target.value)
                    select(null)
                  }}
                />
                <div className="queue-items" onKeyDown={onListKey}>
                  {groups.length === 0 ? (
                    <p className="muted small">{t('approvals.list.none')}</p>
                  ) : (
                    groups.map((group) => (
                      <div key={group.state} role="group" aria-label={t(`approvals.filter.${group.state}` as TextKey)}>
                        {filter === 'all' && (
                          <div className="queue-group" aria-hidden="true">
                            {t(`approvals.filter.${group.state}` as TextKey)} · {number(group.items.length)}
                          </div>
                        )}
                        {group.items.map((approval) => (
                          <ListItem
                            key={approval.id}
                            approval={approval}
                            cancelled={approval.action !== 'cancel' && cancelledAt(list, approval) !== null}
                            selected={approval.id === selected?.id}
                            focusable={approval.id === reachable}
                            onPick={() => select(approval.id)}
                          />
                        ))}
                      </div>
                    ))
                  )}
                </div>
                {hidden > 0 && (
                  <span className="muted small">
                    {t('approvals.list.hidden', { count: number(hidden), days: number(KEEP_CANCELLED_DAYS) })}
                  </span>
                )}
                <span className="muted small keys-hint">{t('approvals.list.keys')}</span>
              </section>
              <section ref={detailPane} className="card queue-detail">
                {selected === null ? (
                  <p className="muted small">{t('approvals.list.none')}</p>
                ) : (
                  <RequestCard
                    key={selected.id}
                    api={api}
                    approval={selected}
                    approver={approver}
                    busy={busyId === selected.id}
                    flash={flash === selected.id}
                    steps={stepsOf(list, selected)}
                    cancelledAt={cancelledAt(list, selected)}
                    onApprove={() => void approve(selected)}
                    onReject={() => void reject(selected)}
                    onSend={() => void send(selected)}
                    onBack={() => select(null)}
                  />
                )}
              </section>
            </div>
          )}

          {formOpen && (
            <ProposalPanel
              api={api}
              schedule={schedule}
              pool={pool}
              me={me}
              candidate={params.get('candidate') ?? ''}
              describe={explain}
              onAdded={added}
              onClose={() => setFormOpen(false)}
            />
          )}

          {auditOpen && (
            <AuditPanel
              events={events}
              audit={audit}
              sentCount={sentCount}
              onPick={(id) => {
                setChosen('all')
                setQuery('')
                select(id)
                setFlash(id)
                setAuditOpen(false)
              }}
              onClose={() => setAuditOpen(false)}
            />
          )}
        </>
      )}
    </div>
  )
}
