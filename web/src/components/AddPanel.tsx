// The side panel that adds CVs to the pool. Files are chosen, dropped or
// taken from a folder, listed first, and sent only when the person says so;
// under each file the candidate's details can be typed, and they go with
// that file alone. Every file goes to the API as it is: the CV text comes
// from the reading model (a few seconds a page), never from the browser.
// While files are being read the panel cannot be closed: the reading would
// go on with no one to see what failed. A batch where every file went in
// closes it; one with a failure keeps it open on the list of files.
import { useCallback, useId, useState } from 'react'
import { ApiError, NO_IDENTITY, type Api, type IdentityInput } from '../api/client'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import type { Picked } from '../lib/picked'
import { FileDrop } from './FileDrop'
import { IdentityFields } from './IdentityFields'
import { Modal } from './Modal'
import { UploadQueue, type QueueItem, type QueueState } from './UploadQueue'
import { Coded } from './Coded'
import { InfoTip } from './InfoTip'

type Notice = { kind: 'ok' | 'error'; text: string } | null

// A file waiting to be sent, with what was typed for it.
// `shown`: its details were opened once. The boxes are made only then (a
// folder of hundreds of files would otherwise build hundreds of country
// lists) and kept after, so a box closed and opened again still shows the
// phone number that will be sent.
type Staged = { key: number; file: File; identity: IdentityInput; shown: boolean }

const typedFor = (identity: IdentityInput) =>
  Object.values(identity).some((value) => value.trim() !== '')

export function AddPanel({
  api,
  onChanged,
  onDone,
  onClose,
}: {
  api: Api
  // Read the pool again; called once a batch is done.
  onChanged: () => Promise<unknown>
  // A batch where every file went in closes the panel and says so on the
  // page; with a failure the panel stays, to show which file failed.
  onDone: (report: string) => void
  onClose: () => void
}) {
  const { t, number } = useI18n()
  const titleId = useId()
  const [staged, setStaged] = useState<Staged[]>([])
  const [skipped, setSkipped] = useState(0)
  const [nextKey, setNextKey] = useState(0)
  const [busy, setBusy] = useState(false)
  // The files of the batch and for how long the one being read has been
  // read: a scanned page takes seconds.
  const [queue, setQueue] = useState<QueueItem[]>([])
  const [seconds, setSeconds] = useState(0)
  const [notice, setNotice] = useState<Notice>(null)

  const describe = useCallback(
    (error: unknown): string => {
      if (error instanceof ApiError && error.unreachable) return t('common.error.network')
      const detail = error instanceof Error ? error.message : String(error)
      return t('common.error.server', { detail: shownDetail(detail, t) })
    },
    [t],
  )

  function onPicked(picked: Picked) {
    if (picked.files.length === 0) {
      setNotice({
        kind: 'error',
        text: t('pool.add.skippedFiles', { count: number(picked.skipped) }),
      })
      return
    }
    setNotice(null)
    setQueue([])
    setSkipped((count) => count + picked.skipped)
    setStaged((list) => [
      ...list,
      ...picked.files.map((file, index) => ({
        key: nextKey + index,
        file,
        identity: NO_IDENTITY,
        shown: false,
      })),
    ])
    setNextKey((key) => key + picked.files.length)
  }

  function typeFor(key: number, identity: IdentityInput) {
    setStaged((list) => list.map((item) => (item.key === key ? { ...item, identity } : item)))
  }

  function toggle(key: number, open: boolean) {
    if (!open) return
    setStaged((list) => list.map((item) => (item.key === key ? { ...item, shown: true } : item)))
  }

  function drop(key: number) {
    setStaged((list) => list.filter((item) => item.key !== key))
  }

  function mark(id: number, state: QueueState, reason?: string) {
    setQueue((items) => items.map((item) => (item.id === id ? { ...item, state, reason } : item)))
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

  // Send the files one after the other, so the order of the pool is the order
  // they were listed in, and report what went in and what did not. The loop
  // stops when the pool is full (every file after it would be refused too)
  // or the API does not answer.
  async function addAll() {
    const batch = staged
    const left = skipped
    setStaged([])
    setSkipped(0)
    setBusy(true)
    setNotice(null)
    setQueue(batch.map((item, index) => ({ id: index, name: item.file.name, state: 'waiting' })))
    let done = 0
    let unchanged = 0
    let updated = 0
    let failed = 0
    let firstError: unknown = null
    let stopped = false
    for (const [index, item] of batch.entries()) {
      if (stopped) {
        mark(index, 'skipped')
        continue
      }
      mark(index, 'reading')
      const timer = startReading()
      try {
        const created = await api.uploadCvFile(
          item.file,
          typedFor(item.identity) ? item.identity : undefined,
        )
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
      await onChanged()
    } catch (error) {
      firstError ??= error
    }
    setBusy(false)
    const out = left > 0 ? ' ' + t('pool.add.skippedFiles', { count: number(left) }) : ''
    if (failed === 0 && firstError === null) {
      // What went in, what was already there and what was replaced.
      const parts = [
        done > 0 || (unchanged === 0 && updated === 0) ? t('pool.add.done', { count: done }) : null,
        updated > 0 ? t('pool.add.updated', { count: updated }) : null,
        unchanged > 0 ? t('pool.add.known', { count: unchanged }) : null,
      ].filter((part) => part !== null)
      onDone(parts.join(' ') + out)
    } else if (failed === 0) {
      setNotice({ kind: 'error', text: describe(firstError) })
    } else if (done === 0) {
      setNotice({ kind: 'error', text: describe(firstError) + out })
    } else {
      setNotice({ kind: 'error', text: t('pool.add.partial', { done, failed }) + out })
    }
  }

  return (
    <Modal labelledBy={titleId} onClose={busy ? null : onClose} variant="side">
      <div className="row between">
        <h2 id={titleId} className="h2">
          {t('pool.add.title')}
        </h2>
        <button
          type="button"
          className="icon-btn small"
          data-autofocus
          disabled={busy}
          aria-label={t('pool.dialog.close')}
          data-tip={busy ? t('pool.add.busyClose') : t('pool.dialog.close')}
          onClick={onClose}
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
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </div>
      <p className="muted small">{t('pool.add.hint')}</p>
      <FileDrop disabled={busy} onPicked={onPicked} />
      {staged.length > 0 && (
        <section className="stack staged" aria-labelledby="staged-title">
          <h3 id="staged-title" className="h3">
            {t('pool.stage.title', { count: number(staged.length) })}
          </h3>
          <div className="title-row tip-anchor">
            <p className="muted small">{t('pool.stage.short')}</p>
            <InfoTip label={t('pool.stage.short')}>{t('pool.stage.hint')}</InfoTip>
          </div>
          <ol className="staged-list scroll-y" aria-label={t('pool.stage.list')}>
            {staged.map((item) => (
              <li key={item.key} className="staged-item">
                <details
                  className="optional"
                  onToggle={(event) => toggle(item.key, event.currentTarget.open)}
                >
                  <summary>
                    <span className="queue-name" translate="no">
                      {item.file.name}
                    </span>
                    {' · '}
                    <span className={typedFor(item.identity) ? 'ok-text' : 'muted'}>
                      {typedFor(item.identity)
                        ? t('pool.stage.typed')
                        : t('pool.identity.optional')}
                    </span>
                  </summary>
                  {item.shown && (
                    <div className="stack">
                      <IdentityFields
                        value={item.identity}
                        onChange={(identity) => typeFor(item.key, identity)}
                      />
                    </div>
                  )}
                </details>
                <button
                  type="button"
                  className="icon-btn small"
                  aria-label={t('pool.stage.removeOne', { name: item.file.name })}
                  data-tip={t('pool.stage.removeOne', { name: item.file.name })}
                  onClick={() => drop(item.key)}
                >
                  <svg
                    width="14"
                    height="14"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    aria-hidden="true"
                  >
                    <path d="M6 6l12 12M18 6L6 18" />
                  </svg>
                </button>
              </li>
            ))}
          </ol>
          <div className="row end">
            <button
              type="button"
              className="btn ghost compact"
              onClick={() => {
                setStaged([])
                setSkipped(0)
              }}
            >
              {t('pool.stage.cancel')}
            </button>
            <button type="button" className="btn primary compact" onClick={() => void addAll()}>
              {t('pool.stage.start', { count: number(staged.length) })}
            </button>
          </div>
        </section>
      )}
      <UploadQueue items={queue} seconds={seconds} busy={busy} onClear={() => setQueue([])} />
      <div role="status" aria-live="polite">
        {notice && (
          <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'}>
            <Coded text={notice.text} />
          </p>
        )}
      </div>
    </Modal>
  )
}
