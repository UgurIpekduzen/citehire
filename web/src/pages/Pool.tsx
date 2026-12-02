import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError, NO_IDENTITY, type Api, type CvSummary, type IdentityInput } from '../api/client'
import { useApi } from '../api/context'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { ConfirmIdentity } from '../components/ConfirmIdentity'
import { CvDialog } from '../components/CvDialog'
import { IdentityFields } from '../components/IdentityFields'
import { FileDrop } from '../components/FileDrop'
import type { Picked } from '../lib/picked'
import { UploadQueue, type QueueItem, type QueueState } from '../components/UploadQueue'

type Notice = { kind: 'ok' | 'error'; text: string } | null

export function Pool({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const { t, number } = useI18n()
  const [cvs, setCvs] = useState<CvSummary[] | null>(null)
  // The titles of the postings people applied to; an id stands in for a
  // title that cannot be read.
  const [titles, setTitles] = useState<Map<string, string>>(new Map())
  const [selected, setSelected] = useState<string | null>(null)
  // What was read last, with the pseudonym it belongs to: showing it only
  // while that pseudonym is the chosen one needs no resetting.
  const [loaded, setLoaded] = useState<{ pseudonym: string; content: string } | null>(
    null,
  )
  const content = loaded !== null && loaded.pseudonym === selected ? loaded.content : null
  const [busy, setBusy] = useState(false)
  // The files of the batch and for how long the one being read has been
  // read: a scanned page takes seconds.
  const [queue, setQueue] = useState<QueueItem[]>([])
  const [seconds, setSeconds] = useState(0)
  const [notice, setNotice] = useState<Notice>(null)
  // What a person typed for the one file to be added, and the CV whose
  // identity is being confirmed.
  const [identity, setIdentity] = useState<IdentityInput>(NO_IDENTITY)
  const [confirming, setConfirming] = useState<string | null>(null)
  const typed = Object.values(identity).some((value) => value.trim() !== '')
  const waiting = (cvs ?? []).filter((cv) => cv.identity === 'uncertain').length
  const inPart = (cvs ?? []).filter((cv) => cv.partly_read).length
  const apart = (cvs ?? []).filter((cv) => cv.dates_apart).length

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

  function mark(id: number, state: QueueState, reason?: string) {
    setQueue((items) => items.map((item) => (item.id === id ? { ...item, state, reason } : item)))
  }

  // Send the files one after the other, so the order of the pool is the order
  // they were given, and report what went in and what did not. The loop stops
  // when the pool is full (every file after it would be refused as well).
  async function addAll({ files, skipped }: Picked) {
    setBusy(true)
    setNotice(null)
    const items: QueueItem[] = files.map((file, index) => ({
      id: index,
      name: file.name,
      state: 'waiting',
    }))
    setQueue(items)
    let done = 0
    let unchanged = 0
    let updated = 0
    let failed = 0
    let firstError: unknown = null
    let stopped = false
    for (const [index, file] of files.entries()) {
      if (stopped) {
        mark(index, 'skipped')
        continue
      }
      mark(index, 'reading')
      const timer = startReading()
      try {
        const created = await api.uploadCvFile(file, typed ? identity : undefined)
        // The typed values belong to the CV that just went in.
        if (typed) setIdentity(NO_IDENTITY)
        if (created.status === 'unchanged') unchanged += 1
        else if (created.status === 'updated') updated += 1
        else done += 1
        mark(index, created.status === 'unchanged' ? 'known' : created.status)
      } catch (error) {
        failed += 1
        firstError ??= error
        mark(index, 'failed', describe(error))
        // 409: the pool is full. No answer at all: nothing will be read.
        if (error instanceof ApiError && (error.status === 409 || error.unreachable)) {
          stopped = true
        }
      } finally {
        stopReading(timer)
      }
    }
    try {
      await refresh()
    } catch (error) {
      firstError ??= error
    }
    setBusy(false)
    const left =
      skipped > 0 ? ' ' + t('pool.add.skippedFiles', { count: number(skipped) }) : ''
    if (failed === 0) {
      // What went in, what was already there and what was replaced.
      const parts = [
        done > 0 || (unchanged === 0 && updated === 0)
          ? t('pool.add.done', { count: done })
          : null,
        updated > 0 ? t('pool.add.updated', { count: updated }) : null,
        unchanged > 0 ? t('pool.add.known', { count: unchanged }) : null,
      ].filter((part) => part !== null)
      setNotice({ kind: 'ok', text: parts.join(' ') + left })
    } else if (done === 0) {
      setNotice({ kind: 'error', text: describe(firstError) + left })
    } else {
      setNotice({ kind: 'error', text: t('pool.add.partial', { done, failed }) + left })
    }
  }

  // Every file goes to the API as it is: the CV text comes from the reading
  // model alone (a few seconds a page), never from the browser.
  async function onPicked(picked: Picked) {
    if (picked.files.length === 0) {
      setNotice({
        kind: 'error',
        text: t('pool.add.skippedFiles', { count: number(picked.skipped) }),
      })
      return
    }
    if (typed && picked.files.length > 1) {
      setNotice({ kind: 'error', text: t('pool.identity.oneFile') })
      return
    }
    await addAll(picked)
  }

  async function confirm(pseudonym: string, given: IdentityInput) {
    try {
      await api.confirmIdentity(pseudonym, given)
      setConfirming(null)
      setNotice({ kind: 'ok', text: t('pool.identity.done', { pseudonym }) })
      await refresh()
    } catch (error) {
      setNotice({ kind: 'error', text: describe(error) })
    }
  }

  function startReading(): number {
    const started = Date.now()
    setSeconds(0)
    return window.setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000)
  }

  function stopReading(timer: number) {
    window.clearInterval(timer)
    setSeconds(0)
  }

  return (
    <div className="stack-lg">
      <div className="stack">
        <h1 className="h1">{t('pool.title')}</h1>
        <p className="lead">{t('pool.intro')}</p>
      </div>

      <section className="card stack" aria-labelledby="add-title">
        <h2 id="add-title" className="h2">
          {t('pool.add.title')}
        </h2>
        <p className="muted small">{t('pool.add.hint')}</p>
        <details className="optional">
          <summary>{t('pool.identity.optional')}</summary>
          <div className="stack">
            <p className="muted small">{t('pool.identity.optionalHint')}</p>
            <IdentityFields value={identity} onChange={setIdentity} disabled={busy} />
          </div>
        </details>
        <FileDrop disabled={busy} onPicked={(picked) => void onPicked(picked)} />
        <UploadQueue
          items={queue}
          seconds={seconds}
          busy={busy}
          onClear={() => setQueue([])}
        />
        <div role="status" aria-live="polite">
          {notice && (
            <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'}>
              {notice.text}
            </p>
          )}
        </div>
      </section>

      {waiting > 0 && (
        <p className="notice bad">{t('pool.identity.waiting', { count: number(waiting) })}</p>
      )}
      {inPart > 0 && (
        <p className="notice bad">{t('pool.partly.notice', { count: number(inPart) })}</p>
      )}
      {apart > 0 && (
        <p className="notice bad">{t('pool.apart.notice', { count: number(apart) })}</p>
      )}
      {confirming !== null && (
        <ConfirmIdentity
          key={confirming}
          pseudonym={confirming}
          onConfirm={(given) => confirm(confirming, given)}
          onClose={() => setConfirming(null)}
        />
      )}

      <div className="split">
        <section className="card flush grow" aria-label={t('pool.table.label')}>
          {cvs === null ? (
            <p className="muted pad">{t('common.loading')}</p>
          ) : cvs.length === 0 ? (
            <p className="muted pad">{t('pool.empty')}</p>
          ) : (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">{t('pool.table.candidate')}</th>
                    <th scope="col">{t('pool.table.size')}</th>
                    <th scope="col">{t('pool.table.source')}</th>
                    <th scope="col">{t('pool.table.identity')}</th>
                    <th scope="col">{t('pool.table.output')}</th>
                  </tr>
                </thead>
                <tbody>
                  {cvs.map((cv) => (
                    <tr
                      key={cv.pseudonym}
                      className={cv.pseudonym === selected ? 'picked' : undefined}
                    >
                      <td className="mono">{cv.pseudonym}</td>
                      <td>{t('pool.table.sizeValue', { count: number(cv.characters) })}</td>
                      <td>
                        <span className="row">
                          {cv.origins.map((origin) => {
                            const applicant = origin.source === 'application'
                            // The chip is short; the posting is in its tooltip and
                            // its label for a screen reader.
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
                                title={note}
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
                          <span
                            className={
                              cv.identity === 'confirmed'
                                ? 'chip ok'
                                : cv.identity === 'uncertain'
                                  ? 'chip warn'
                                  : 'chip neutral'
                            }
                          >
                            {t(`pool.identity.state.${cv.identity ?? 'guessed'}`)}
                          </span>
                          {cv.partly_read && (
                            <span
                              className="chip warn"
                              title={t('pool.partly.note')}
                              aria-label={t('pool.partly.note')}
                            >
                              {t('pool.partly.chip')}
                            </span>
                          )}
                          {cv.dates_apart && (
                            <span
                              className="chip warn"
                              title={t('pool.apart.note')}
                              aria-label={t('pool.apart.note')}
                            >
                              {t('pool.apart.chip')}
                            </span>
                          )}
                          {cv.pending_cv && (
                            <span
                              className="chip warn"
                              title={t('pool.pending.note')}
                              aria-label={t('pool.pending.note')}
                            >
                              {t('pool.pending.chip')}
                            </span>
                          )}
                          {cv.identity === 'uncertain' && (
                            <button
                              type="button"
                              className="btn ghost small"
                              aria-label={t('pool.identity.confirmLabel', { pseudonym: cv.pseudonym })}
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
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <aside className="side stack">
          <section className="card locked stack">
            <h2 className="h2 locked-title">
              <svg
                aria-hidden="true"
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <rect x="4" y="11" width="16" height="10" rx="2" />
                <path d="M8 11V7a4 4 0 0 1 8 0v4" />
              </svg>
              {t('pool.locked.title')}
            </h2>
            <dl className="facts">
              <dt>{t('pool.locked.name')}</dt>
              <dd className="mono">••••••••</dd>
              <dt>{t('pool.locked.email')}</dt>
              <dd className="mono">••••••••</dd>
              <dt>{t('pool.locked.phone')}</dt>
              <dd className="mono">••••••••</dd>
            </dl>
            <p className="small">{t('pool.locked.hint')}</p>
          </section>
          <Link className="btn primary" to="/">
            {t('pool.next')}
          </Link>
        </aside>
      </div>

      {selected !== null && (
        <CvDialog pseudonym={selected} content={content} onClose={() => setSelected(null)} />
      )}
    </div>
  )
}
