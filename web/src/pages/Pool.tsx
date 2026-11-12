import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { ApiError, MAX_TEXT_CHARS, type Api, type CvSummary } from '../api/client'
import { useApi } from '../api/context'
import { useI18n } from '../i18n/context'
import { SAMPLE_CVS } from '../sample/sampleCvs'
import { shownDetail } from '../lib/detail'

type Notice = { kind: 'ok' | 'error'; text: string } | null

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
        if (current) setNotice({ kind: 'error', text: describe(error) })
      })
    return () => {
      current = false
    }
  }, [api, selected, describe])

  // Send the texts one after the other, so the order of the pool is the order
  // they were given, and report what went in and what did not.
  async function addAll(texts: readonly string[]) {
    setBusy(true)
    setNotice(null)
    let done = 0
    let unchanged = 0
    let updated = 0
    let failed = 0
    let last: string | null = null
    let firstError: unknown = null
    for (const body of texts) {
      try {
        const created = await api.uploadCv(body)
        last = created.pseudonym
        if (created.status === 'unchanged') unchanged += 1
        else if (created.status === 'updated') updated += 1
        else done += 1
      } catch (error) {
        failed += 1
        firstError ??= error
      }
    }
    try {
      await refresh()
    } catch (error) {
      firstError ??= error
    }
    if (last !== null) setSelected(last)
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

  async function onFiles(files: FileList | null) {
    if (files === null || files.length === 0) return
    const texts = await Promise.all(Array.from(files, (file) => file.text()))
    if (fileInput.current) fileInput.current.value = ''
    await addAll(texts)
  }

  const total = cvs?.length ?? 0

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
              {busy ? t('pool.add.busy') : t('pool.add.submit')}
            </button>
            <label className="btn ghost" aria-disabled={busy}>
              {t('pool.add.files')}
              <input
                ref={fileInput}
                type="file"
                accept=".txt,text/plain"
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

      <div className="tile">
        <div className="tile-number">{number(total)}</div>
        <div className="tile-label">{t('pool.count.label')}</div>
      </div>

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
                  </tr>
                </thead>
                <tbody>
                  {cvs.map((cv) => (
                    <tr
                      key={cv.pseudonym}
                      className={cv.pseudonym === selected ? 'picked' : undefined}
                    >
                      <td>
                        <button
                          type="button"
                          className="link mono"
                          aria-current={cv.pseudonym === selected}
                          aria-label={t('pool.table.open', { pseudonym: cv.pseudonym })}
                          onClick={() => setSelected(cv.pseudonym)}
                        >
                          {cv.pseudonym}
                        </button>
                      </td>
                      <td>{t('pool.table.sizeValue', { count: number(cv.characters) })}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <aside className="side stack" aria-label={t('pool.agent.title')}>
          <section className="card stack">
            <h2 className="h2">
              {selected ? <span className="mono">{selected}</span> : null}
              {selected ? ' · ' : ''}
              {t('pool.agent.title')}
            </h2>
            {content === null ? (
              <p className="muted small">{t('pool.agent.none')}</p>
            ) : (
              <>
                <p className="muted small">{t('pool.agent.hint')}</p>
                <pre className="content" translate="no">
                  {content}
                </pre>
              </>
            )}
          </section>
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
    </div>
  )
}
