import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, type Api, type CvSummary, type IdentityInput } from '../api/client'
import { useApi } from '../api/context'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { DEFAULT_SORT, addedAt, nextSort, shownRows, type Sort, type SortKey } from '../lib/poolOrder'
import type { TextKey } from '../locales'
import { AddPanel } from '../components/AddPanel'
import { ConfirmIdentity } from '../components/ConfirmIdentity'
import { CvDialog } from '../components/CvDialog'
import { EraseDialog } from '../components/EraseDialog'
import { RoleNote } from '../components/RoleNote'
import { useRole } from '../role/context'
import { Coded } from '../components/Coded'
import { TipChip } from '../components/TipChip'

type Notice = { kind: 'ok' | 'error'; text: string } | null

// The columns a click on the header sorts, with their titles.
const SORTED: { key: SortKey; label: TextKey }[] = [
  { key: 'added', label: 'pool.table.added' },
  { key: 'size', label: 'pool.table.size' },
  { key: 'source', label: 'pool.table.source' },
  { key: 'identity', label: 'pool.table.identity' },
]

// The CV pool: the table takes the page and scrolls in its own box (the
// pool holds up to 500 CVs, so no pages); adding CVs opens a side panel.
export function Pool({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const { t, number, lang } = useI18n()
  const [cvs, setCvs] = useState<CvSummary[] | null>(null)
  // The titles of the postings people applied to; an id stands in for a
  // title that cannot be read.
  const [titles, setTitles] = useState<Map<string, string>>(new Map())
  const [selected, setSelected] = useState<string | null>(null)
  // What was read last, with the pseudonym it belongs to: showing it only
  // while that pseudonym is the chosen one needs no resetting.
  const [loaded, setLoaded] = useState<{ pseudonym: string; content: string } | null>(null)
  const content = loaded !== null && loaded.pseudonym === selected ? loaded.content : null
  const [notice, setNotice] = useState<Notice>(null)
  const [adding, setAdding] = useState(false)
  const recruits = useRole().role === 'recruiter'
  const [confirming, setConfirming] = useState<string | null>(null)
  const [erasing, setErasing] = useState<string | null>(null)
  const [sort, setSort] = useState<Sort>(DEFAULT_SORT)
  const [query, setQuery] = useState('')
  // Where the focus goes once an erased row is gone with its button.
  const search = useRef<HTMLInputElement>(null)
  const waiting = (cvs ?? []).filter((cv) => cv.identity === 'uncertain').length
  const inPart = (cvs ?? []).filter((cv) => cv.partly_read).length
  const apart = (cvs ?? []).filter((cv) => cv.dates_apart).length
  const rows = cvs === null ? [] : shownRows(cvs, sort, query)
  const when = new Intl.DateTimeFormat(lang, { dateStyle: 'medium', timeStyle: 'short', hourCycle: 'h23' })

  const describe = useCallback(
    (error: unknown): string => {
      if (error instanceof ApiError && error.unreachable) {
        return t('common.error.network')
      }
      const detail = error instanceof Error ? error.message : String(error)
      return t('common.error.server', { detail: shownDetail(detail, t) })
    },
    [t],
  )

  const refresh = useCallback(async (): Promise<CvSummary[]> => {
    const list = await api.listCvs()
    setCvs(list)
    return list
  }, [api])

  useEffect(() => {
    let current = true
    api
      .listPostings()
      .then((list) => {
        if (current) setTitles(new Map(list.map((p) => [p.posting_id, p.title ?? p.posting_id])))
      })
      .catch(() => undefined)
    return () => {
      current = false
    }
  }, [api])

  // Reading the pool and the chosen CV is synchronizing with the API, which
  // is what an effect is for; the state is set when the answer comes.
  useEffect(() => {
    let current = true
    api
      .listCvs()
      .then((list) => current && setCvs(list))
      .catch((error: unknown) => {
        if (!current) return
        setCvs([])
        setNotice({ kind: 'error', text: describe(error) })
      })
    return () => {
      current = false
    }
  }, [api, describe])

  useEffect(() => {
    if (selected === null) return
    let current = true
    api
      .readCv(selected)
      .then((cv) => current && setLoaded({ pseudonym: cv.pseudonym, content: cv.content }))
      .catch((error: unknown) => {
        if (!current) return
        // There is nothing to show in the window: close it, say why.
        setSelected(null)
        setNotice({ kind: 'error', text: describe(error) })
      })
    return () => {
      current = false
    }
  }, [api, selected, describe])

  // The window stays open on a failure, with what was typed, and says why.
  async function confirm(pseudonym: string, typed: IdentityInput): Promise<string | null> {
    try {
      await api.confirmIdentity(pseudonym, typed)
    } catch (error) {
      return describe(error)
    }
    setConfirming(null)
    setNotice({ kind: 'ok', text: t('pool.identity.done', { pseudonym }) })
    try {
      await refresh()
    } catch (error) {
      setNotice({ kind: 'error', text: describe(error) })
    }
    return null
  }

  async function erased(pseudonym: string) {
    setErasing(null)
    if (selected === pseudonym) setSelected(null)
    setNotice({ kind: 'ok', text: t('pool.erase.done', { pseudonym }) })
    try {
      await refresh()
    } catch (error) {
      setNotice({ kind: 'error', text: describe(error) })
    }
    search.current?.focus()
  }

  function header(key: SortKey, label: TextKey) {
    const on = sort.key === key
    const arrow = on ? (sort.dir === 'asc' ? '▲' : '▼') : '▲▼'
    return (
      <th
        scope="col"
        key={key}
        aria-sort={on ? (sort.dir === 'asc' ? 'ascending' : 'descending') : undefined}
      >
        <button type="button" className="sort" onClick={() => setSort(nextSort(sort, key))}>
          {t(label)}
          <span className="sort-arrow" aria-hidden="true">
            {arrow}
          </span>
        </button>
      </th>
    )
  }

  return (
    <div className="pool-page">
      <div className="pool-head">
        <div className="pool-title">
          <h1 className="h1">{t('pool.title')}</h1>
          <p className="lead">{t('pool.intro')}</p>
        </div>
        <div className="row pool-actions">
          {recruits && (
            <button type="button" className="btn ghost" onClick={() => setAdding(true)}>
              {t('pool.add.open')}
            </button>
          )}
          <Link className="btn primary" to="/shortlist">
            {t('pool.next')}
          </Link>
        </div>
      </div>

      {!recruits && <RoleNote needs="recruiter" text="pool.role.note" />}

      <div role="status" aria-live="polite" className="pool-notices">
        {notice && (
          <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'}>
            <Coded text={notice.text} />
          </p>
        )}
      </div>
      {waiting > 0 && (
        <p className="notice bad">{t('pool.identity.waiting', { count: number(waiting) })}</p>
      )}
      {inPart > 0 && (
        <p className="notice bad">{t('pool.partly.notice', { count: number(inPart) })}</p>
      )}
      {apart > 0 && (
        <p className="notice bad">{t('pool.apart.notice', { count: number(apart) })}</p>
      )}

      <section
        className={cvs !== null && cvs.length === 0 ? 'card flush pool-card bare' : 'card flush pool-card'}
        aria-label={t('pool.table.label')}
      >
        {cvs === null ? (
          <p className="muted pad">{t('common.loading')}</p>
        ) : cvs.length === 0 ? (
          <p className="muted pad">{t('pool.empty')}</p>
        ) : (
          <>
            <div className="row pool-tools">
              <input
                ref={search}
                type="search"
                className="text-input pool-search"
                aria-label={t('pool.search.label')}
                placeholder={t('pool.search.placeholder')}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
              <span className="muted small push-right" aria-live="polite">
                {query.trim() === ''
                  ? t('pool.search.count', { count: number(cvs.length) })
                  : t('pool.search.found', {
                      count: number(rows.length),
                      total: number(cvs.length),
                    })}
              </span>
            </div>
            <div className="pool-table" tabIndex={0} aria-label={t('pool.table.label')}>
              <table>
                <thead>
                  <tr>
                    <th scope="col">{t('pool.table.candidate')}</th>
                    {SORTED.map((column) => header(column.key, column.label))}
                    <th scope="col">{t('pool.table.output')}</th>
                    {recruits && (
                      <th scope="col">
                        <span className="visually-hidden">{t('pool.erase.column')}</span>
                      </th>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((cv) => {
                    const at = addedAt(cv)
                    return (
                      <tr
                        key={cv.pseudonym}
                        className={cv.pseudonym === selected ? 'picked' : undefined}
                      >
                        <td className="mono">{cv.pseudonym}</td>
                        <td className="nowrap">
                          {at === null ? (
                            <span
                              className="muted"
                              data-tip={t('pool.table.noDate')}
                              aria-label={t('pool.table.noDate')}
                            >
                              —
                            </span>
                          ) : (
                            <time dateTime={at}>{when.format(new Date(at))}</time>
                          )}
                        </td>
                        <td className="nowrap">
                          {t('pool.table.sizeValue', { count: number(cv.characters) })}
                        </td>
                        <td>
                          <span className="row">
                            {cv.origins.map((origin) => {
                              const applicant = origin.source === 'application'
                              // The chip is short; the posting is in its tooltip
                              // and its label for a screen reader.
                              const note = applicant
                                ? t('pool.table.fromApplicantNote', {
                                    posting: titles.get(origin.posting_id) ?? origin.posting_id,
                                    consent: origin.consent,
                                  })
                                : t('pool.table.fromRecruiterNote')
                              return (
                                <span
                                  key={`${origin.source}/${origin.posting_id}`}
                                  className={applicant ? 'chip ok' : 'chip neutral'}
                                  data-tip={note}
                                  aria-label={note}
                                >
                                  {applicant
                                    ? t('pool.table.fromApplicant')
                                    : t('pool.table.fromRecruiter')}
                                </span>
                              )
                            })}
                          </span>
                        </td>
                        <td>
                          <span className="row">
                            <TipChip
                              kind={
                                cv.identity === 'confirmed'
                                  ? 'ok'
                                  : cv.identity === 'uncertain'
                                    ? 'warn'
                                    : 'neutral'
                              }
                              tip={t(`pool.identity.tip.${cv.identity ?? 'guessed'}`)}
                            >
                              {t(`pool.identity.state.${cv.identity ?? 'guessed'}`)}
                            </TipChip>
                            {cv.partly_read && (
                              <span
                                className="chip warn"
                                data-tip={t('pool.partly.note')}
                                aria-label={t('pool.partly.note')}
                              >
                                {t('pool.partly.chip')}
                              </span>
                            )}
                            {cv.dates_apart && (
                              <span
                                className="chip warn"
                                data-tip={t('pool.apart.note')}
                                aria-label={t('pool.apart.note')}
                              >
                                {t('pool.apart.chip')}
                              </span>
                            )}
                            {cv.pending_cv && (
                              <span
                                className="chip warn"
                                data-tip={t('pool.pending.note')}
                                aria-label={t('pool.pending.note')}
                              >
                                {t('pool.pending.chip')}
                              </span>
                            )}
                            {cv.identity !== 'confirmed' && (
                              <button
                                type="button"
                                className="btn ghost small"
                                aria-label={t('pool.identity.confirmLabel', {
                                  pseudonym: cv.pseudonym,
                                })}
                                onClick={() => setConfirming(cv.pseudonym)}
                              >
                                {t('pool.identity.confirm')}
                              </button>
                            )}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn ghost small"
                            aria-label={t('pool.table.inspectLabel', { pseudonym: cv.pseudonym })}
                            onClick={() => setSelected(cv.pseudonym)}
                          >
                            {t('pool.table.inspect')}
                          </button>
                        </td>
                        {recruits && (
                          <td>
                            <button
                              type="button"
                              className="icon-btn small erase"
                              aria-label={t('pool.erase.label', { pseudonym: cv.pseudonym })}
                              data-tip={t('pool.erase.label', { pseudonym: cv.pseudonym })}
                              onClick={() => setErasing(cv.pseudonym)}
                            >
                              <svg
                                width="16"
                                height="16"
                                viewBox="0 0 24 24"
                                fill="none"
                                stroke="currentColor"
                                strokeWidth="2"
                                strokeLinecap="round"
                                strokeLinejoin="round"
                                aria-hidden="true"
                              >
                                <path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" />
                              </svg>
                            </button>
                          </td>
                        )}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
              {rows.length === 0 && <p className="muted pad">{t('pool.search.none')}</p>}
            </div>
          </>
        )}
      </section>

      {recruits && adding && (
        <AddPanel
          api={api}
          onChanged={refresh}
          onDone={(report) => {
            setAdding(false)
            setNotice({ kind: 'ok', text: report })
          }}
          onClose={() => setAdding(false)}
        />
      )}
      {confirming !== null && (
        <ConfirmIdentity
          key={confirming}
          pseudonym={confirming}
          onConfirm={(typed) => confirm(confirming, typed)}
          onClose={() => setConfirming(null)}
        />
      )}
      {recruits && erasing !== null && (
        <EraseDialog
          key={erasing}
          api={api}
          pseudonym={erasing}
          onErased={(pseudonym) => void erased(pseudonym)}
          onClose={() => setErasing(null)}
        />
      )}
      {selected !== null && (
        <CvDialog pseudonym={selected} content={content} onClose={() => setSelected(null)} />
      )}
    </div>
  )
}
