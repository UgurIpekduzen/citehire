import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { ApiError, MAX_TEXT_CHARS, type Api, type CvSummary } from '../api/client'
import { useApi } from '../api/context'
import { useI18n } from '../i18n/context'
import { SAMPLE_CVS } from '../sample/sampleCvs'
import { shownDetail } from '../lib/detail'
import { CvDialog } from '../components/CvDialog'

type Notice = { kind: 'ok' | 'error'; text: string } | null

function isTextFile(file: File): boolean {
  return file.type === 'text/plain' || file.name.toLowerCase().endsWith('.txt')
}

export function Pool({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const { t, number } = useI18n()
  const [cvs, setCvs] = useState<CvSummary[] | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  // What was read last, with the pseudonym it belongs to: showing it only
  // while that pseudonym is the chosen one needs no resetting.
  const [loaded, setLoaded] = useState<{ pseudonym: string; content: string } | null>(
    null,
  )
  const content = loaded !== null && loaded.pseudonym === selected ? loaded.content : null
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  // The file being read and for how long: a scanned page takes seconds.
  const [reading, setReading] = useState<{ name: string; seconds: number } | null>(null)
  const [notice, setNotice] = useState<Notice>(null)
  const fileInput = useRef<HTMLInputElement>(null)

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

  // Send the texts one after the other, so the order of the pool is the order
  // they were given, and report what went in and what did not.
  async function addAll(items: readonly (string | File)[]) {
    setBusy(true)
    setNotice(null)
    let done = 0
    let unchanged = 0
    let updated = 0
    let failed = 0
    let firstError: unknown = null
    for (const body of items) {
      const timer = typeof body === 'string' ? null : startReading(body.name)
      try {
        const created =
          typeof body === 'string' ? await api.uploadCv(body) : await api.uploadCvFile(body)
        if (created.status === 'unchanged') unchanged += 1
        else if (created.status === 'updated') updated += 1
        else done += 1
      } catch (error) {
        failed += 1
        firstError ??= error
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
    if (failed === 0) {
      // What went in, what was already there and what was replaced.
      const parts = [
        done > 0 || (unchanged === 0 && updated === 0)
          ? t('pool.add.done', { count: done })
          : null,
        updated > 0 ? t('pool.add.updated', { count: updated }) : null,
        unchanged > 0 ? t('pool.add.known', { count: unchanged }) : null,
      ].filter((part) => part !== null)
      setNotice({ kind: 'ok', text: parts.join(' ') })
    } else if (done === 0) {
      setNotice({ kind: 'error', text: describe(firstError) })
    } else {
      setNotice({ kind: 'error', text: t('pool.add.partial', { done, failed }) })
    }
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    const body = text.trim()
    if (body === '') {
      setNotice({ kind: 'error', text: t('pool.add.empty') })
      return
    }
    if (body.length > MAX_TEXT_CHARS) {
      setNotice({
        kind: 'error',
        text: t('pool.add.tooLong', { max: number(MAX_TEXT_CHARS) }),
      })
      return
    }
    // The text is cleared once it has gone, so the identity lines the user
    // pasted do not stay on the screen.
    setText('')
    await addAll([body])
  }

  // A text file is read here and sent as text; a PDF or an image goes to the
  // API as it is, which reads it (a few seconds a scanned page).
  async function onFiles(files: FileList | null) {
    if (files === null || files.length === 0) return
    const picked = Array.from(files)
    const items = await Promise.all(
      picked.map((file) => (isTextFile(file) ? file.text() : Promise.resolve(file))),
    )
    if (fileInput.current) fileInput.current.value = ''
    await addAll(items)
  }

  function startReading(name: string): number {
    const started = Date.now()
    setReading({ name, seconds: 0 })
    return window.setInterval(
      () => setReading({ name, seconds: Math.floor((Date.now() - started) / 1000) }),
      1000,
    )
  }

  function stopReading(timer: number | null) {
    if (timer !== null) window.clearInterval(timer)
    setReading(null)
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
        <form className="stack" onSubmit={onSubmit}>
          <label className="field">
            <span className="field-label">{t('pool.add.textLabel')}</span>
            <textarea
              value={text}
              rows={6}
              placeholder={t('pool.add.textPlaceholder')}
              onChange={(event) => setText(event.target.value)}
              disabled={busy}
              translate="no"
            />
          </label>
          <div className="row">
            <button type="submit" className="btn primary" disabled={busy}>
              {reading !== null
                ? t('pool.add.reading', { name: reading.name, seconds: reading.seconds })
                : busy
                  ? t('pool.add.busy')
                  : t('pool.add.submit')}
            </button>
            <label className="btn ghost" aria-disabled={busy}>
              {t('pool.add.files')}
              <input
                ref={fileInput}
                type="file"
                accept=".txt,text/plain,.pdf,application/pdf,.png,image/png,.jpg,.jpeg,image/jpeg"
                multiple
                className="visually-hidden"
                disabled={busy}
                onChange={(event) => void onFiles(event.target.files)}
              />
            </label>
            <button
              type="button"
              className="btn ghost"
              disabled={busy}
              onClick={() => void addAll(SAMPLE_CVS)}
            >
              {t('pool.add.sample')}
            </button>
          </div>
          <p className="muted small">{t('pool.add.sampleNote')}</p>
        </form>
        <div role="status" aria-live="polite">
          {notice && (
            <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'}>
              {notice.text}
            </p>
          )}
        </div>
      </section>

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
          <Link className="btn primary" to="/job">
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
