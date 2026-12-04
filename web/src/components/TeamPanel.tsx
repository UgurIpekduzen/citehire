import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError, type Api, type Member } from '../api/client'
import { useAuth } from '../auth/context'
import { useI18n } from '../i18n/context'
import { shownDetail } from '../lib/detail'
import { useTeam } from '../team/context'
import { Coded } from './Coded'
import { TokenGate } from './TokenGate'

// The hiring team, kept on the System page: the people who ask, decide and
// erase, a short label and a role each. The records carry the label, so a
// first name or a short label is asked for, not a full name (the server
// refuses one, as it refuses an address in any text of an approval).
// Taking a person off the list changes nothing they did; it is asked once
// more in the row, as one click was enough before (2026-12-04).
export function TeamPanel({ api }: { api: Api }) {
  const { t } = useI18n()
  const { hasToken, forget } = useAuth()
  const { members, me, reload } = useTeam()
  const [name, setName] = useState('')
  const [role, setRole] = useState('')
  const [editing, setEditing] = useState<Member | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  // The person whose removal waits for a yes.
  const [removing, setRemoving] = useState<Member | null>(null)
  const keep = useRef<HTMLButtonElement>(null)

  // The question takes the focus on its safe answer.
  useEffect(() => {
    if (removing !== null) keep.current?.focus()
  }, [removing])

  if (!hasToken) return <TokenGate message={null} />

  async function remove(member: Member) {
    setRemoving(null)
    await run(() => api.removeMember(member.id), t('status.team.removed', { name: member.name }))
  }

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true)
    setNotice(null)
    try {
      await action()
      await reload()
      setNotice({ kind: 'ok', text: done })
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) forget()
      const detail = error instanceof Error ? error.message : String(error)
      setNotice({ kind: 'error', text: t('common.error.server', { detail: shownDetail(detail, t) }) })
    } finally {
      setBusy(false)
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault()
    const typed = { name: name.trim(), role: role.trim() }
    if (typed.name === '' || typed.role === '') return
    await run(() => api.addMember(typed.name, typed.role), t('status.team.added', { name: typed.name }))
    setName('')
    setRole('')
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (editing === null) return
    const changed = editing
    await run(
      () => api.changeMember(changed.id, changed.name.trim(), changed.role.trim()),
      t('status.team.saved', { name: changed.name.trim() }),
    )
    setEditing(null)
  }

  return (
    <section id="team" className="card stack" aria-labelledby="team-title">
      <h2 id="team-title" className="h2">
        {t('status.team.title')}
      </h2>
      <p className="muted small">{t('status.team.text')}</p>
      {members !== null && members.length === 0 && (
        <p className="notice bad">{t('status.team.empty')}</p>
      )}
      {members !== null && members.length > 0 && (
        <ul className="team-list">
          {members.map((member) =>
            editing?.id === member.id ? (
              <li key={member.id}>
                <form className="team-row" onSubmit={(event) => void save(event)}>
                  <input
                    className="text-input"
                    aria-label={t('status.team.name')}
                    maxLength={60}
                    value={editing.name}
                    onChange={(event) => setEditing({ ...editing, name: event.target.value })}
                  />
                  <input
                    className="text-input"
                    aria-label={t('status.team.role')}
                    maxLength={60}
                    value={editing.role}
                    onChange={(event) => setEditing({ ...editing, role: event.target.value })}
                  />
                  <button type="submit" className="btn primary compact" disabled={busy}>
                    {t('status.team.save')}
                  </button>
                  <button type="button" className="btn ghost compact" onClick={() => setEditing(null)}>
                    {t('status.team.cancel')}
                  </button>
                </form>
              </li>
            ) : (
              <li key={member.id} className="team-row">
                <span className="team-name" translate="no">
                  {member.name}
                  {me?.id === member.id && <span className="muted"> {t('status.team.you')}</span>}
                </span>
                <span className="muted">{member.role}</span>
                {removing?.id === member.id ? (
                  <div
                    className="team-confirm"
                    role="group"
                    aria-label={t('status.team.confirm', { name: member.name })}
                    onKeyDown={(event) => {
                      if (event.key === 'Escape') setRemoving(null)
                    }}
                  >
                    <span>{t('status.team.confirm', { name: member.name })}</span>
                    <button type="button" className="btn danger compact" disabled={busy} onClick={() => void remove(member)}>
                      {t('status.team.removeYes')}
                    </button>
                    <button ref={keep} type="button" className="btn ghost compact" onClick={() => setRemoving(null)}>
                      {t('status.team.cancel')}
                    </button>
                  </div>
                ) : (
                  <>
                <button
                  type="button"
                  className="btn ghost compact"
                  disabled={busy}
                  aria-label={t('status.team.editOne', { name: member.name })}
                  onClick={() => setEditing(member)}
                >
                  {t('status.team.edit')}
                </button>
                <button
                  type="button"
                  className="btn ghost compact"
                  disabled={busy}
                  aria-label={t('status.team.removeOne', { name: member.name })}
                  onClick={() => setRemoving(member)}
                >
                  {t('status.team.remove')}
                </button>
                  </>
                )}
              </li>
            ),
          )}
        </ul>
      )}
      <form className="team-row" onSubmit={(event) => void add(event)} aria-label={t('status.team.addLabel')}>
        <input
          className="text-input"
          aria-label={t('status.team.name')}
          placeholder={t('status.team.name')}
          maxLength={60}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <input
          className="text-input"
          aria-label={t('status.team.role')}
          placeholder={t('status.team.role')}
          maxLength={60}
          value={role}
          onChange={(event) => setRole(event.target.value)}
        />
        <button type="submit" className="btn primary compact" disabled={busy || !name.trim() || !role.trim()}>
          {t('status.team.add')}
        </button>
      </form>
      <div role="status" aria-live="polite">
        {notice && (
          <p className={notice.kind === 'ok' ? 'notice ok' : 'notice bad'}>
            <Coded text={notice.text} />
          </p>
        )}
      </div>
    </section>
  )
}
