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
import { units } from '../lib/alternatives'
import { segments } from '../lib/highlight'
import { visible } from '../lib/visible'
import { useAuth } from '../auth/context'
import { Coded } from '../components/Coded'
import { InfoTip } from '../components/InfoTip'
import { TokenGate } from '../components/TokenGate'

type Notice = { kind: 'ok' | 'error'; text: string } | null

// Above this many requirements the page says that the list slows the scan.
// Each one is a question of its own for every CV, two when it is not met:
// about 25 seconds a CV at this length (2026-12-08, one RTX 3060).
const LONG_LIST = 25

const CATEGORIES = [
  'gender',
  'age',
  'military_service',
  'marital_status',
  'family',
  'religion',
  'disability',
  'ethnicity',
  'health',
  'national_origin',
] as const

function toInputs(requirements: readonly Requirement[]): RequirementInput[] {
  return requirements.map((r) => ({
    skill: r.skill,
    importance: r.importance,
    min_years: r.min_years,
    quote: r.quote,
    group: r.group,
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
  // Whether an upload sends the text to a cloud model, said by the button.
  const [cloud, setCloud] = useState(false)
  // Such an upload spends the person's key, so it needs the API token.
  const { hasToken, forget } = useAuth()
  const [refused, setRefused] = useState(false)
  const needsKey = cloud && !hasToken
  const [text, setText] = useState('')
  const [items, setItems] = useState<RequirementInput[]>([])
  const [dirty, setDirty] = useState(false)
  const [newSkill, setNewSkill] = useState('')
  const [newImportance, setNewImportance] = useState<Importance>('required')
  const [busy, setBusy] = useState<'extract' | 'approve' | null>(null)
  // The text of a posting that is open shows as a document with its
  // requirements marked; it is a box to type in only while it is edited (or
  // while no posting is open yet).
  const [editing, setEditing] = useState(false)
  // The requirement a pointer or the keyboard is on: its place in the text lights up.
  const [active, setActive] = useState<string | null>(null)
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
    setEditing(false)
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
      .readCloud()
      .then((state) => current && setCloud(state.enabled && !state.paused))
      .catch(() => current && setCloud(false))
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
      if (made.read_by === 'cloud') setNotice({ kind: 'ok', text: t('job.cloud.read') })
      else if (made.cloud_skipped) {
        setNotice({ kind: 'ok', text: t(`job.cloud.skipped.${made.cloud_skipped}`) })
      }
      setPostingId(made.posting_id)
      setPostings(await api.listPostings())
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        // No key, or one the API does not take; cloud reading may have been
        // turned on after this screen was opened.
        forget()
        setCloud(true)
        setRefused(hasToken)
      } else {
        setNotice({ kind: 'error', text: describe(error) })
      }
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

  // A new posting starts from an empty box; the earlier one stays kept.
  function startNew() {
    setNotice(null)
    setPosting(null)
    setPostingId(null)
    setText('')
    setItems([])
    setDirty(false)
    setEditing(false)
  }

  function cancelEdit() {
    setText(posting?.text ?? '')
    setEditing(false)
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

  // A list approved and unchanged needs no second approval: approving it
  // again would throw its judgements away and judge every CV once more.
  function openShortlist() {
    if (posting === null) return
    setPostingId(posting.posting_id)
    navigate('/shortlist')
  }

  const weights = posting?.weights ?? { required: 2, preferred: 1 }
  const label = (item: RequirementInput) =>
    item.min_years ? t('job.req.years', { skill: item.skill, years: number(item.min_years) }) : item.skill
  const group = (importance: Importance) => items.filter((i) => i.importance === importance)
  const approved = posting?.approved === true && !dirty

  // The text of the open posting, cut where the quotes of the requirements
  // stand. A requirement added by hand has no quote and marks nothing.
  const quoted = items.filter((item) => item.quote)
  const parts =
    posting === null
      ? []
      : segments(
          text,
          quoted.map((item) => item.quote as string),
        )
  const reading = posting !== null && !editing

  // Alternatives move together: one cannot be demanded and another wished
  // for, or the group would mean nothing.
  const together = (a: RequirementInput, b: RequirementInput) => a === b || (!!a.group && a.group === b.group)

  function setImportance(item: RequirementInput, importance: Importance) {
    change(items.map((i) => (together(i, item) ? { ...i, importance } : i)))
  }

  function remove(item: RequirementInput) {
    const rest = items.filter((i) => i !== item)
    // One alternative left by itself is a plain requirement.
    const alone = rest.filter((i) => together(i, item)).length === 1
    change(alone ? rest.map((i) => (together(i, item) ? { ...i, group: null } : i)) : rest)
  }

  function split(item: RequirementInput) {
    change(items.map((i) => (together(i, item) ? { ...i, group: null } : i)))
  }

  // One requirement as a row: its name, the switch between required and
  // preferred, the button to take it out, and the words of the posting it
  // was read from.
  function row(item: RequirementInput) {
    const required = item.importance === 'required'
    return (
      <div
        key={item.skill}
        className={active === item.skill ? 'req-row lit' : 'req-row'}
        onMouseEnter={() => setActive(item.skill)}
        onMouseLeave={() => setActive(null)}
        onFocus={() => setActive(item.skill)}
        onBlur={() => setActive(null)}
      >
        <span className="req-name">{label(item)}</span>
        <span
          className="imp-switch"
          role="group"
          aria-label={t('job.req.importanceOf', { skill: item.skill })}
        >
          <button
            type="button"
            className={required ? 'on' : undefined}
            aria-pressed={required}
            aria-label={required ? undefined : t('job.req.makeRequired', { skill: item.skill })}
            onClick={() => setImportance(item, 'required')}
          >
            {t('job.req.optionRequired')}
          </button>
          <button
            type="button"
            className={required ? undefined : 'on'}
            aria-pressed={!required}
            aria-label={required ? t('job.req.makePreferred', { skill: item.skill }) : undefined}
            onClick={() => setImportance(item, 'preferred')}
          >
            {t('job.req.short.preferred')}
          </button>
        </span>
        <button
          type="button"
          className="icon-btn small"
          aria-label={t('job.req.remove', { skill: item.skill })}
          onClick={() => remove(item)}
        >
          ×
        </button>
        <span className="req-quote" translate="no">
          {item.quote ? `“${visible(item.quote)}”` : t('job.req.manual')}
        </span>
      </div>
    )
  }

  function column(importance: Importance) {
    const rows = group(importance)
    const heading = `req-head-${importance}`
    return (
      <div className="stack">
        <span
          id={heading}
          className="label weight-label"
          tabIndex={0}
          data-tip={t('job.req.weight', {
            required: number(weights.required),
            preferred: number(weights.preferred),
          })}
        >
          {t(importance === 'required' ? 'job.req.required' : 'job.req.preferred', {
            count: number(units(rows).length),
            weight: number(weights[importance]),
          })}
        </span>
        {rows.length === 0 ? (
          <p className="muted small">{t('job.req.groupEmpty')}</p>
        ) : (
          // A long group scrolls inside its own column, so one long column does
          // not stretch the page; the focus stop lets a keyboard reach it.
          <div className="req-list" role="group" aria-labelledby={heading} tabIndex={0}>
            {units(rows).map((unit) =>
              unit.length === 1 ? (
                row(unit[0])
              ) : (
                <div
                  key={unit[0].group}
                  className="req-alt"
                  role="group"
                  aria-label={t('job.alt.of', { skills: unit.map((i) => i.skill).join(', ') })}
                >
                  <div className="req-alt-head">
                    <span className="small strong">{t('job.alt.title')}</span>
                    <button
                      type="button"
                      className="btn ghost compact"
                      aria-label={t('job.alt.splitOf', { skills: unit.map((i) => i.skill).join(', ') })}
                      onClick={() => split(unit[0])}
                    >
                      {t('job.alt.split')}
                    </button>
                  </div>
                  {unit.map(row)}
                </div>
              ),
            )}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="stack-lg">
      <div className="stack">
        <h1 className="h1">{t('job.title')}</h1>
        <p className="lead">{t('job.intro')}</p>
      </div>

      {/* One plan: text, requirements and approval in one card. */}
      <section className="card plan">
        <div className="plan-part stack job-card">
          <div className="row tip-anchor">
            <label id="job-text-label" htmlFor="job-text" className="h2">
              {t('job.text.label')}
            </label>
            {reading && <InfoTip label={t('job.text.label')}>{t('job.doc.hint')}</InfoTip>}
            {reading && (
              <span className="row doc-legend" aria-hidden="true">
                <mark>{t('job.req.optionRequired')}</mark>
                <mark className="pref">{t('job.req.optionPreferred')}</mark>
              </span>
            )}
            {reading && (
              <button
                type="button"
                className="btn ghost compact push-right"
                disabled={busy !== null}
                onClick={() => setEditing(true)}
              >
                {t('job.text.edit')}
              </button>
            )}
          </div>
          {postings.length > 0 && (
            <div className="job-pick">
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
              {(posting !== null || text !== '') && (
                <button type="button" className="btn ghost" disabled={busy !== null} onClick={startNew}>
                  {t('job.new')}
                </button>
              )}
            </div>
          )}
          <div className="text-box">
            {reading ? (
              <div
                id="job-text"
                className="job-doc"
                role="document"
                aria-labelledby="job-text-label"
                tabIndex={0}
                translate="no"
              >
                {parts.map((part, index) => {
                  if (part.marked.length === 0) return visible(part.text)
                  const hit = part.marked.map((n) => quoted[n])
                  const lit = hit.some((item) => item.skill === active)
                  const required = hit.some((item) => item.importance === 'required')
                  const classes = [required ? '' : 'pref', lit ? 'current' : ''].filter(Boolean).join(' ')
                  return (
                    <mark key={index} className={classes || undefined}>
                      {visible(part.text)}
                    </mark>
                  )
                })}
              </div>
            ) : (
              <textarea
                id="job-text"
                value={text}
                placeholder={t('job.text.placeholder')}
                onChange={(event) => setText(event.target.value)}
                disabled={busy !== null}
                translate="no"
              />
            )}
          </div>
          {reading ? (
            // With no requirement left there is nothing to light up, so the way
            // to read the text again is offered here, not only behind "edit the
            // text".
            items.length === 0 && (
              <div className="row">
                <button
                  type="button"
                  className="btn ghost"
                  disabled={busy !== null || needsKey}
                  onClick={() => void extract()}
                >
                  {busy === 'extract' ? t('job.extract.busy') : t('job.extract.again')}
                </button>
              </div>
            )
          ) : (
            <div className="row">
              <button
                type="button"
                className="btn ghost"
                disabled={busy !== null || needsKey}
                onClick={() => void extract()}
              >
                {busy === 'extract'
                  ? t('job.extract.busy')
                  : posting === null
                    ? t('job.extract')
                    : t('job.extract.again')}
              </button>
              {posting !== null && (
                <button type="button" className="btn ghost" disabled={busy !== null} onClick={cancelEdit}>
                  {t('job.text.cancel')}
                </button>
              )}
              <span className="muted small">{t(cloud ? 'job.extract.cloudNote' : 'job.extract.note')}</span>
            </div>
          )}
          {needsKey && (
            <TokenGate message={refused ? 'approvals.token.rejected' : null} text="job.cloud.key" />
          )}
        </div>

        <section className="plan-part stack job-req" aria-labelledby="req-title">
          <div className="row">
            <h2 id="req-title" className="h2">
              {t('job.req.title')}
            </h2>
            {posting !== null && (
              <span className={approved ? 'chip ok' : 'chip warn'}>
                {approved ? t('job.req.approved') : t('job.req.notApproved')}
              </span>
            )}
          </div>
          {items.length > LONG_LIST && (
            <p className="notice warn">{t('job.req.long', { count: number(items.length) })}</p>
          )}
          {items.length === 0 ? (
            <p className="muted small">{t('job.req.empty')}</p>
          ) : (
            <div className="req-cols">
              {column('required')}
              {column('preferred')}
            </div>
          )}
          <form className="add req-add" onSubmit={onAdd}>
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
                {t('job.dropped.summary', {
                  count: number(posting.dropped.length),
                })}
              </summary>
              <ul>
                {posting.dropped.map((d) => (
                  <li key={d.skill} translate="no">
                    {t('job.dropped.item', {
                      skill: d.skill,
                      reason: d.reason,
                    })}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>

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
                      (CATEGORIES as readonly string[]).includes(c) ? t(`job.category.${c}` as TextKey) : c,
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

        <div className="plan-part plan-bar bar">
          <div className="stack tight">
            <strong>
              {poolCount === 0
                ? t('job.footer.empty')
                : t('job.footer.pool', { count: number(poolCount ?? 0) })}
            </strong>
            <span className="muted small">{t(approved ? 'job.footer.approved' : 'job.footer.note')}</span>
          </div>
          <button
            type="button"
            className="btn primary"
            disabled={posting === null || items.length === 0 || busy !== null}
            data-tip={items.length === 0 && posting !== null ? t('job.approve.none') : undefined}
            onClick={approved ? openShortlist : () => void approve()}
          >
            {busy === 'approve' ? t('job.approve.busy') : approved ? t('job.open') : t('job.approve')}
          </button>
        </div>
      </section>
    </div>
  )
}
