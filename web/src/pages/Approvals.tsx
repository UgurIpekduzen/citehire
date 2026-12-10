// The approval queue: every interview proposal, its changes and what became
// of them. A list on the left, grouped by what is still to be done, and the
// request picked on the right, with its letter and the decision. The page
// is as tall as the window; only the list and the request scroll. The
// request picked is kept in the address (`?request=`), so a reload or a
// link opens it again. On a phone the list and the request take turns.
// The list comes a page at a time, filtered and counted on the server
// (GET /approvals/page): the records are never deleted. A request a link
// names that the page lacks comes with the page and stands on top. The
// findings of the record check stand in a band over the queue, only when
// there are some. Nothing here shows a candidate's identity.
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { useSearchParams } from 'react-router'
import {
  ApiError,
  type Api,
  type Approval,
  type RescheduleInput,
  type ApprovalPage,
  type AuditSummary,
  type CvSummary,
} from '../api/client'
import { AuditFindings } from '../components/AuditFindings'
import { ProposalPanel } from '../components/ProposalPanel'
import { RequestEdit } from '../components/RequestEdit'
import { RequestCard } from '../components/RequestCard'
import { TokenGate } from '../components/TokenGate'
import { useAuth } from '../auth/context'
import { actorName } from '../lib/actor'
import { useRole } from '../role/context'
import { useApi } from '../api/context'
import { useSchedule } from '../api/useSchedule'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { shownDetail } from '../lib/detail'
import { findingsTitle } from '../lib/findings'
import { INTERVIEW_KINDS } from '../lib/interviewKinds'
import { cancelledAt, grouped, stepsOf, type Filter } from '../lib/queue'
import { Coded } from '../components/Coded'

// A page of the list (decided 2026-12-04 on the sketch: about two screens).
const PAGE = 30
// The most one call reloads after a decision (MAX_PAGE in queue.py).
const MOST = 300

// What the queue shows before its first page, or when it could not be read.
const NO_PAGE: ApprovalPage = {
  state: 'all',
  items: [],
  related: [],
  linked: null,
  counts: { pending: 0, approved: 0, sent: 0, rejected: 0, edited: 0 },
  groups: { pending: 0, approved: 0, sent: 0, rejected: 0, edited: 0 },
  total: 0,
  hidden: 0,
  hidden_days: 30,
  next_offset: null,
}

/** The requests of both lists, each once: the newer copy wins. */
function merged(first: readonly Approval[], second: readonly Approval[]): Approval[] {
  const byId = new Map<number, Approval>()
  for (const a of [...first, ...second]) byId.set(a.id, a)
  return [...byId.values()]
}

/** A page with the next one added under it. */
function withNext(was: ApprovalPage, next: ApprovalPage): ApprovalPage {
  const items = merged(was.items, next.items)
  const linked = was.linked !== null && items.some((a) => a.id === was.linked?.id) ? null : was.linked
  return { ...next, items, related: merged(was.related, next.related), linked }
}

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
  const clock = new Intl.DateTimeFormat(lang, { hour: '2-digit', hourCycle: 'h23', minute: '2-digit' })
  const stamp = new Intl.DateTimeFormat(lang, { dateStyle: 'short', timeStyle: 'short', hourCycle: 'h23' })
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
    who: actorName(t, approval.requested_by),
    // The date and the hour stay on one line: a narrow list broke them.
    when: stamp.format(new Date(approval.requested_at)).replace(/ /g, '\u00a0'),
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
  const i18n = useI18n()
  const { t, number } = i18n
  const { hasToken, forget } = useAuth()
  const [params, setParams] = useSearchParams()
  const [page, setPage] = useState<ApprovalPage | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  // List the requests of interviews cancelled long ago too.
  const [oldCancels, setOldCancels] = useState(false)
  const [audit, setAudit] = useState<AuditSummary | null>(null)
  const [pool, setPool] = useState<CvSummary[]>([])
  const { role } = useRole()
  const recruits = role === 'recruiter'
  const decides = role === 'manager'
  const [busyId, setBusyId] = useState<number | null>(null)
  // The waiting invitation whose window of changes is open.
  const [editing, setEditing] = useState<Approval | null>(null)
  const [notice, setNotice] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const [gateMessage, setGateMessage] = useState<TextKey | null>(null)
  const [formOpen, setFormOpen] = useState(params.has('candidate'))
  // The filter a person picked; null: the one the queue opens on.
  const [chosen, setChosen] = useState<Filter | null>(null)
  const [query, setQuery] = useState('')
  // The request a finding of the record check led to.
  const [flash, setFlash] = useState<number | null>(null)
  // The request picked. The address keeps a copy for a reload or a link;
  // the page reads its own, as the router applies a new address after the
  // render that follows a click (the list would show another request for a
  // moment).
  const [picked, setPicked] = useState<number | null>(() => {
    const id = Number(params.get('request'))
    return Number.isInteger(id) && id > 0 ? id : null
  })
  // The request a link or a finding opened: it stands on top of the
  // list when the page does not hold it, until another is picked.
  const [linkedId, setLinkedId] = useState<number | null>(picked)
  // The pick as the next call to the server should see it; a handler sets
  // it with the state.
  const pickedNow = useRef<number | null>(picked)
  // Raised to read the first page again when nothing else changed (a
  // finding names a request the page may lack).
  const [again, setAgain] = useState(0)

  // The request a finding led to takes the focus and is lit for a moment;
  // its line in the list scrolls into sight.
  useEffect(() => {
    if (flash === null) return
    // The pane is already at the top of the request: the focus does not
    // scroll it under its own edge.
    document.getElementById(`request-${flash}`)?.focus({ preventScroll: true })
    document.querySelector(`[data-request="${flash}"]`)?.scrollIntoView?.({ block: 'nearest' })
    const timer = window.setTimeout(() => setFlash(null), 2000)
    return () => window.clearTimeout(timer)
  }, [flash])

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

  // The first page for the filter, the code typed and the old cancels,
  // with the request picked when the page lacks it.
  const typed = query.trim()
  const firstPage = useCallback(
    (limit: number) =>
      api.pageApprovals({ state: chosen, candidate: typed, oldCancels, limit, request: pickedNow.current }),
    [api, chosen, typed, oldCancels],
  )

  // After a decision: the list again as far as it was shown.
  const loaded = page?.items.length ?? 0
  const reload = useCallback(async () => {
    const [next, summary] = await Promise.all([
      firstPage(Math.min(Math.max(PAGE, loaded), MOST)),
      api.readAudit(),
    ])
    setPage(next)
    setAudit(summary)
  }, [api, firstPage, loaded])

  useEffect(() => {
    if (!hasToken) return
    let current = true
    Promise.all([api.readAudit(), api.listCvs()])
      .then(([summary, cvs]) => {
        if (!current) return
        setAudit(summary)
        setPool(cvs)
      })
      .catch((error: unknown) => {
        if (current) failed(error)
      })
    return () => {
      current = false
    }
  }, [api, hasToken, failed])

  useEffect(() => {
    if (!hasToken) return
    let current = true
    firstPage(PAGE)
      .then((next) => {
        if (!current) return
        setPage(next)
        setGateMessage(null)
      })
      .catch((error: unknown) => {
        if (!current) return
        setPage(NO_PAGE)
        failed(error)
      })
    return () => {
      current = false
    }
  }, [firstPage, hasToken, failed, again])

  // A finding's request, opened in the queue whatever the filter shows.
  function openFound(id: number) {
    setChosen('all')
    setQuery('')
    select(id)
    setLinkedId(id)
    setAgain((n) => n + 1)
    setFlash(id)
  }

  async function loadMore() {
    if (page === null || page.next_offset === null) return
    setLoadingMore(true)
    try {
      const next = await api.pageApprovals({
        state: page.state,
        candidate: typed,
        oldCancels,
        offset: page.next_offset,
        limit: PAGE,
      })
      setPage((was) => (was === null ? next : withNext(was, next)))
    } catch (error) {
      failed(error)
    } finally {
      setLoadingMore(false)
    }
  }

  // Pick a request: kept in the address, without a step in the history.
  const select = useCallback(
    (id: number | null) => {
      pickedNow.current = id
      setPicked(id)
      setLinkedId((was) => (was === id ? was : null))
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
    // The request stays on screen when it leaves the filter of the list.
    select(approval.id)
    setBusyId(approval.id)
    setNotice(null)
    try {
      await api.decide(approval.id, true, 'manager', '')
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
    select(approval.id)
    setBusyId(approval.id)
    setNotice(null)
    try {
      await api.decide(approval.id, false, 'manager', '')
      await reload()
    } catch (error) {
      failed(error)
    } finally {
      setBusyId(null)
    }
  }

  // Changes an invitation that waits: the new request takes its place in
  // the queue and is the one shown. A refusal is said on the page and the
  // window stays open with what was typed.
  async function revise(approval: Approval, input: RescheduleInput): Promise<boolean> {
    setBusyId(approval.id)
    setNotice(null)
    let made: Approval
    try {
      made = await api.reviseRequest(approval.id, { ...input, requested_by: 'recruiter' })
    } catch (error) {
      failed(error)
      return false
    } finally {
      setBusyId(null)
    }
    select(made.id)
    try {
      await reload()
    } catch (error) {
      failed(error)
    }
    setNotice({ kind: 'ok', text: t('approvals.edit.done', { pseudonym: made.pseudonym }) })
    return true
  }

  async function added(made: Approval) {
    select(made.id)
    try {
      await reload()
    } catch (error) {
      failed(error)
    }
    setFormOpen(false)
    setChosen(null)
    setQuery('')
    setNotice({ kind: 'ok', text: t('approvals.new.done', { pseudonym: made.pseudonym }) })
  }

  const shownPage = page ?? NO_PAGE
  const count = shownPage.counts
  const filter = chosen ?? shownPage.state
  // The server filtered and ordered the page; the groups give the headings.
  const groups = grouped(shownPage.items, filter, '')
  // A request a link opened that the page does not hold, on top.
  const pinned = shownPage.linked !== null && shownPage.linked.id === linkedId ? shownPage.linked : null
  const flat = [...(pinned ? [pinned] : []), ...groups.flatMap((group) => group.items)]
  // Every request the page brought: the steps of a request and the
  // "cancelled later" mark read them.
  const known = merged(shownPage.related, [...shownPage.items, ...(shownPage.linked ? [shownPage.linked] : [])])
  const every = count.pending + count.approved + count.sent + count.rejected + count.edited
  const nothing = every + shownPage.hidden === 0
  // The request picked, even when the filter no longer lists it (one just
  // decided); else the first of the list. A new filter or search drops the
  // pick, so the request open is always one the list shows then.
  const wanted = known.find((a) => a.id === picked)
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
    // Edited requests show only when there are some.
    ...(count.edited > 0 || filter === 'edited' ? (['edited'] as const) : []),
    'all',
  ]

  return (
    <div className="pool-page approvals-page">
      <div className="page-head">
        <div className="page-title">
          <h1 className="h1">{t('approvals.title')}</h1>
          <p className="lead">{t('approvals.intro')}</p>
        </div>
        {/* The page's own actions stand together at the right of the title:
            the sign-out under the text read as a button that did not fit
            (seen 2026-12-10). Forgetting the key is an action, so it is a
            button of the application, not a link (2026-12-04). */}
        {hasToken && (
          <div className="row page-acts">
            {recruits && (
              <button type="button" className="btn ghost" onClick={() => setFormOpen(true)}>
                {t('approvals.new.open')}
              </button>
            )}
            <button type="button" className="btn ghost" onClick={forget}>
              {t('approvals.token.forget')}
            </button>
          </div>
        )}
      </div>

      {!hasToken ? (
        <TokenGate message={gateMessage} />
      ) : (
        <>
          {decides && <p className="who-line small">{t('approvals.who.decides')}</p>}

          {/* The record check shows only when it found something: a clean
              check is said on the System page, not here (2026-12-04). */}
          {audit !== null && (audit.findings ?? []).length > 0 && (
            <section
              className={audit.violations > 0 ? 'banner bad-note audit-band' : 'banner warn-note audit-band'}
              aria-labelledby="audit-band-title"
            >
              <div className="stack tight grow">
                <strong id="audit-band-title">{findingsTitle(i18n, audit.violations, audit.warnings)}</strong>
                <span className="small">{t('approvals.audit.banner.text')}</span>
                <AuditFindings findings={audit.findings ?? []} onPick={openFound} />
              </div>
            </section>
          )}

          <div role="status" aria-live="polite" className="pool-notices">
            {notice && (
              <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'}>
                <Coded text={notice.text} />
              </p>
            )}
          </div>

          {page === null ? (
            <p className="muted" role="status">
              {t('approvals.loading')}
            </p>
          ) : nothing ? (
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
                      <span className="queue-count">
                        {number(key === 'all' ? every : count[key])}
                      </span>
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
                  {pinned && (
                    <div role="group" aria-label={t('approvals.list.linked')}>
                      <div className="queue-group" aria-hidden="true">
                        {t('approvals.list.linked')}
                      </div>
                      <ListItem
                        approval={pinned}
                        cancelled={pinned.action !== 'cancel' && cancelledAt(known, pinned) !== null}
                        selected={pinned.id === selected?.id}
                        focusable={pinned.id === reachable}
                        onPick={() => select(pinned.id)}
                      />
                    </div>
                  )}
                  {groups.length === 0 ? (
                    <p className="muted small">{t('approvals.list.none')}</p>
                  ) : (
                    groups.map((group) => (
                      <div key={group.state} role="group" aria-label={t(`approvals.filter.${group.state}` as TextKey)}>
                        {filter === 'all' && (
                          <div className="queue-group" aria-hidden="true">
                            {t(`approvals.filter.${group.state}` as TextKey)} · {number(shownPage.groups[group.state])}
                          </div>
                        )}
                        {group.items.map((approval) => (
                          <ListItem
                            key={approval.id}
                            approval={approval}
                            cancelled={approval.action !== 'cancel' && cancelledAt(known, approval) !== null}
                            selected={approval.id === selected?.id}
                            focusable={approval.id === reachable}
                            onPick={() => select(approval.id)}
                          />
                        ))}
                      </div>
                    ))
                  )}
                  {shownPage.next_offset !== null && (
                    <div className="queue-more">
                      <span className="muted small">
                        {t('approvals.list.shown', {
                          shown: number(shownPage.items.length),
                          total: number(shownPage.total),
                        })}
                      </span>
                      <button
                        type="button"
                        className="btn ghost compact"
                        disabled={loadingMore}
                        onClick={() => void loadMore()}
                      >
                        {loadingMore
                          ? t('approvals.list.moreBusy')
                          : t('approvals.list.more', {
                              count: number(Math.min(PAGE, shownPage.total - shownPage.items.length)),
                            })}
                      </button>
                    </div>
                  )}
                </div>
                {shownPage.hidden > 0 && (
                  <span className="muted small">
                    {oldCancels
                      ? t('approvals.list.oldShown', { days: number(shownPage.hidden_days) })
                      : t('approvals.list.hidden', {
                          count: number(shownPage.hidden),
                          days: number(shownPage.hidden_days),
                        })}{' '}
                    <button
                      type="button"
                      className="link small"
                      onClick={() => {
                        setOldCancels(!oldCancels)
                        select(null)
                      }}
                    >
                      {oldCancels ? t('approvals.list.hideOld') : t('approvals.list.showOld')}
                    </button>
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
                    decides={decides}
                    busy={busyId === selected.id}
                    flash={flash === selected.id}
                    steps={stepsOf(known, selected)}
                    cancelledAt={cancelledAt(known, selected)}
                    keepDays={shownPage.hidden_days}
                    onApprove={() => void approve(selected)}
                    onReject={() => void reject(selected)}
                    onSend={() => void send(selected)}
                    onEdit={recruits ? () => setEditing(selected) : undefined}
                    onOpenRequest={openFound}
                    onBack={() => select(null)}
                  />
                )}
              </section>
            </div>
          )}

          {recruits && editing && (
            <RequestEdit
              api={api}
              approval={editing}
              schedule={schedule}
              busy={busyId === editing.id}
              onSave={(input) => revise(editing, input)}
              onClose={() => setEditing(null)}
            />
          )}

          {recruits && formOpen && (
            <ProposalPanel
              api={api}
              schedule={schedule}
              pool={pool}
              candidate={params.get('candidate') ?? ''}
              posting={params.get('posting') ?? ''}
              describe={explain}
              onAdded={added}
              onClose={() => setFormOpen(false)}
            />
          )}

        </>
      )}
    </div>
  )
}
