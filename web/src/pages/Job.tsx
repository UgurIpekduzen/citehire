import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import {
  ApiError,
  MAX_TEXT_CHARS,
  type Api,
  type Importance,
  type Posting,
  type PostingSummary,
  type Requirement,
  type RequirementInput,
} from '../api/client'
import { useApi } from '../api/context'
import { useI18n } from '../i18n/context'
import type { TextKey } from '../locales'
import { usePosting } from '../posting/context'
import { shownDetail } from '../lib/detail'
import { Coded } from '../components/Coded'

type Notice = { kind: 'ok' | 'error'; text: string } | null

const CATEGORIES = [
  'gender',
  'age',
  'military_service',
  'marital_status',
  'family',
  'religion',
  'disability',
] as const

function toInputs(requirements: readonly Requirement[]): RequirementInput[] {
  return requirements.map((r) => ({
    skill: r.skill,
    importance: r.importance,
    min_years: r.min_years,
    quote: r.quote,
  }))
}

export function Job({ api: given }: { api?: Api }) {
  const injected = useApi()
  const api = given ?? injected
  const { t, number } = useI18n()
  const navigate = useNavigate()
  const { postingId, setPostingId, snapshots } = usePosting()

  const [postings, setPostings] = useState<PostingSummary[]>([])
  const [poolCount, setPoolCount] = useState<number | null>(null)
  const [posting, setPosting] = useState<Posting | null>(null)
  const [text, setText] = useState('')
  const [items, setItems] = useState<RequirementInput[]>([])
  const [dirty, setDirty] = useState(false)
  const [newSkill, setNewSkill] = useState('')
  const [newImportance, setNewImportance] = useState<Importance>('required')
  const [busy, setBusy] = useState<'extract' | 'approve' | null>(null)
  const [notice, setNotice] = useState<Notice>(null)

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

  const show = useCallback((next: Posting) => {
    setPosting(next)
    setText(next.text)
    setItems(toInputs(next.requirements))
    setDirty(false)
  }, [])

  // The earlier postings, the pool size and the posting that was open.
  useEffect(() => {
    let current = true
    api
      .listPostings()
      .then((list) => current && setPostings(list))
      .catch((error: unknown) => {
        if (current) setNotice({ kind: 'error', text: describe(error) })
      })
    api
      .listCvs()
      .then((list) => current && setPoolCount(list.length))
      .catch(() => current && setPoolCount(null))
    if (postingId !== null) {
      api
        .readPosting(postingId)
        .then((found) => current && show(found))
        .catch(() => current && setPostingId(null))
    }
    return () => {
      current = false
    }
    // Opened once: later changes of the open posting come from this screen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api])

  async function extract() {
    const body = text.trim()
    if (body === '') {
      setNotice({ kind: 'error', text: t('job.extract.empty') })
      return
    }
    if (body.length > MAX_TEXT_CHARS) {
      setNotice({
        kind: 'error',
        text: t('job.extract.tooLong', { max: number(MAX_TEXT_CHARS) }),
      })
      return
    }
    setBusy('extract')
    setNotice(null)
    try {
      const made = await api.uploadPosting(body)
      show(made)
      setPostingId(made.posting_id)
      setPostings(await api.listPostings())
    } catch (error) {
      setNotice({ kind: 'error', text: describe(error) })
    } finally {
      setBusy(null)
    }
  }

  async function choose(id: string) {
    if (id === '') return
    setNotice(null)
    try {
      const found = await api.readPosting(id)
      show(found)
      setPostingId(id)
    } catch (error) {
      setNotice({ kind: 'error', text: describe(error) })
    }
  }

  function change(next: RequirementInput[]) {
    setItems(next)
    setDirty(true)
  }

  function onAdd(event: FormEvent) {
    event.preventDefault()
    const skill = newSkill.trim()
    if (skill === '') return
    if (items.some((item) => item.skill.toLowerCase() === skill.toLowerCase())) {
      setNotice({ kind: 'error', text: t('job.req.duplicate', { skill }) })
      return
    }
    setNotice(null)
    change([...items, { skill, importance: newImportance, min_years: null, quote: null }])
    setNewSkill('')
  }

  async function approve() {
    if (posting === null) return
    setBusy('approve')
    setNotice(null)
    try {
      show(await api.confirmRequirements(posting.posting_id, items))
      // The judgements of this posting were made for the old list and are
      // gone: the shortlist read before is not an answer any more, so the
      // screen shows the scan as it runs.
      snapshots.forget(posting.posting_id)
      setPostingId(posting.posting_id)
      navigate('/shortlist')
    } catch (error) {
      // A protected requirement is refused with its reason in the detail.
      setNotice({ kind: 'error', text: describe(error) })
    } finally {
      setBusy(null)
    }
  }

  const weights = posting?.weights ?? { required: 2, preferred: 1 }
  const label = (item: RequirementInput) =>
    item.min_years
      ? t('job.req.years', { skill: item.skill, years: number(item.min_years) })
      : item.skill
  const group = (importance: Importance) => items.filter((i) => i.importance === importance)
  const approved = posting?.approved === true && !dirty

  function chips(importance: Importance) {
    return (
      <div className="chips">
        {group(importance).map((item) => (
          <span key={item.skill} className={`req ${importance}`}>
            {label(item)}
            <button
              type="button"
              className="x"
              aria-label={t(
                importance === 'required' ? 'job.req.makePreferred' : 'job.req.makeRequired',
                { skill: item.skill },
              )}
              data-tip={t(
                importance === 'required' ? 'job.req.makePreferred' : 'job.req.makeRequired',
                { skill: item.skill },
              )}
              onClick={() =>
                change(
                  items.map((i) =>
                    i === item
                      ? { ...i, importance: importance === 'required' ? 'preferred' : 'required' }
                      : i,
                  ),
                )
              }
            >
              ⇅
            </button>
            <button
              type="button"
              className="x"
              aria-label={t('job.req.remove', { skill: item.skill })}
              onClick={() => change(items.filter((i) => i !== item))}
            >
              ×
            </button>
          </span>
        ))}
      </div>
    )
  }

  return (
    <div className="stack-lg">
      <div className="stack">
        <h1 className="h1">{t('job.title')}</h1>
        <p className="lead">{t('job.intro')}</p>
      </div>

      <div className="split job-split">
        <section className="card stack grow job-card">
          <label htmlFor="job-text" className="h2">
            {t('job.text.label')}
          </label>
          {postings.length > 0 && (
            <label className="field">
              <span className="field-label">{t('job.previous.label')}</span>
              <select
                value={posting?.posting_id ?? ''}
                onChange={(event) => void choose(event.target.value)}
                disabled={busy !== null}
              >
                <option value="">{t('job.previous.none')}</option>
                {postings.map((p) => (
                  <option key={p.posting_id} value={p.posting_id}>
                    {t('job.previous.item', {
                      title: p.title ?? t('job.previous.untitled'),
                      count: number(p.requirements),
                    })}
                  </option>
                ))}
              </select>
            </label>
          )}
          <textarea
            id="job-text"
            className="fixed"
            value={text}
            rows={12}
            placeholder={t('job.text.placeholder')}
            onChange={(event) => setText(event.target.value)}
            disabled={busy !== null}
            translate="no"
          />
          <div className="row">
            <button
              type="button"
              className="btn ghost"
              disabled={busy !== null}
              onClick={() => void extract()}
            >
              {busy === 'extract' ? t('job.extract.busy') : t('job.extract')}
            </button>
            <span className="muted small">{t('job.extract.note')}</span>
          </div>
        </section>

        <section className="card stack side job-card" aria-labelledby="req-title">
          <h2 id="req-title" className="h2">
            {t('job.req.title')}
          </h2>
          {posting !== null && (
            <span className={approved ? 'chip ok' : 'chip warn'}>
              {approved ? t('job.req.approved') : t('job.req.notApproved')}
            </span>
          )}
          <div
            className="req-list stack scroll-y scroll-req"
            tabIndex={0}
            aria-labelledby="req-title"
          >
          {items.length === 0 ? (
            <p className="muted small">{t('job.req.empty')}</p>
          ) : (
            <>
              {group('required').length > 0 && (
                <div className="stack">
                  <span className="label">
                    {t('job.req.required', { weight: number(weights.required) })}
                  </span>
                  {chips('required')}
                </div>
              )}
              {group('preferred').length > 0 && (
                <div className="stack">
                  <span className="label">
                    {t('job.req.preferred', { weight: number(weights.preferred) })}
                  </span>
                  {chips('preferred')}
                </div>
              )}
            </>
          )}
          </div>
          <form className="add" onSubmit={onAdd}>
            <label className="visually-hidden" htmlFor="req-new">
              {t('job.req.addLabel')}
            </label>
            <input
              id="req-new"
              type="text"
              value={newSkill}
              placeholder={t('job.req.addPlaceholder')}
              onChange={(event) => setNewSkill(event.target.value)}
              translate="no"
            />
            <div className="add-row">
              <label className="visually-hidden" htmlFor="req-new-importance">
                {t('job.req.addImportance')}
              </label>
              <select
                id="req-new-importance"
                value={newImportance}
                onChange={(event) => setNewImportance(event.target.value as Importance)}
              >
                <option value="required">{t('job.req.optionRequired')}</option>
                <option value="preferred">{t('job.req.optionPreferred')}</option>
              </select>
              <button type="submit" className="btn primary compact">
                {t('job.req.add')}
              </button>
            </div>
          </form>
          <p className="muted small">{t('job.excluded.add')}</p>
          {posting !== null && posting.dropped.length > 0 && (
            <details className="small">
              <summary>
                {t('job.dropped.summary', { count: number(posting.dropped.length) })}
              </summary>
              <ul>
                {posting.dropped.map((d) => (
                  <li key={d.skill} translate="no">
                    {t('job.dropped.item', { skill: d.skill, reason: d.reason })}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>
      </div>

      {posting?.excluded.map((e) => (
        <section key={e.quote} role="note" className="warn-note">
          <span className="warn-mark" aria-hidden="true">
            !
          </span>
          <div className="stack">
            <strong>{t('job.excluded.title')}</strong>
            <span>
              {t('job.excluded.text', {
                quote: e.quote,
                categories: e.categories
                  .map((c) =>
                    (CATEGORIES as readonly string[]).includes(c)
                      ? t(`job.category.${c}` as TextKey)
                      : c,
                  )
                  .join(', '),
              })}
            </span>
          </div>
        </section>
      ))}

      <div role="status" aria-live="polite">
        {notice && (
          <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'}>
            <Coded text={notice.text} />
          </p>
        )}
      </div>

      <div className="card bar">
        <div className="stack tight">
          <strong>
            {poolCount === 0 ? t('job.footer.empty') : t('job.footer.pool', { count: number(poolCount ?? 0) })}
          </strong>
          <span className="muted small">{t('job.footer.note')}</span>
        </div>
        <button
          type="button"
          className="btn primary"
          disabled={posting === null || items.length === 0 || busy !== null}
          data-tip={items.length === 0 && posting !== null ? t('job.approve.none') : undefined}
          onClick={() => void approve()}
        >
          {busy === 'approve' ? t('job.approve.busy') : t('job.approve')}
        </button>
      </div>
    </div>
  )
}
