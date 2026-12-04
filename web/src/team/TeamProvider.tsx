import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import type { Member } from '../api/client'
import { useApi } from '../api/context'
import { useAuth } from '../auth/context'
import { APPROVER_KEY, storedApprover } from '../lib/approver'
import { TeamContext, type TeamState } from './context'

function remember(name: string | null): void {
  try {
    if (name === null) window.sessionStorage.removeItem(APPROVER_KEY)
    else window.sessionStorage.setItem(APPROVER_KEY, name)
  } catch {
    // Storage closed: the choice holds until the page is reloaded.
  }
}

// One name is one person in any case, as the server folds it.
function same(a: string, b: string): boolean {
  return a.trim().toLocaleLowerCase() === b.trim().toLocaleLowerCase()
}

// Reads the team list with the API key and keeps the person picked for the
// open tab (sessionStorage, by name: a renamed person is picked again).
// The list is read again when the tab comes back into view or the window
// gets the focus, so a change made in another tab shows without a reload
// (until 2026-12-04 it was read once). It is not polled: a team changes
// seldom, and the server checks every name it is given anyway.
export function TeamProvider({ children }: { children: ReactNode }) {
  const api = useApi()
  const { hasToken } = useAuth()
  const [read, setRead] = useState<Member[] | null>(null)
  const [name, setName] = useState(storedApprover)
  // Without the key there is no list, whatever was read with an earlier one.
  const members = hasToken ? read : null

  const reload = useCallback(async () => {
    if (!hasToken) return
    try {
      setRead(await api.listTeam())
    } catch {
      // A screen that needs the list says what failed; the bar shows none.
      setRead(null)
    }
  }, [api, hasToken])

  useEffect(() => {
    if (!hasToken) return
    let current = true
    api
      .listTeam()
      .then((list) => current && setRead(list))
      .catch(() => current && setRead(null))
    return () => {
      current = false
    }
  }, [api, hasToken])

  // Back in view: read the list again.
  useEffect(() => {
    if (!hasToken) return
    const again = () => {
      if (document.visibilityState === 'visible') void reload()
    }
    document.addEventListener('visibilitychange', again)
    window.addEventListener('focus', again)
    return () => {
      document.removeEventListener('visibilitychange', again)
      window.removeEventListener('focus', again)
    }
  }, [hasToken, reload])

  const pick = useCallback(
    (id: number | null) => {
      const found = members?.find((m) => m.id === id) ?? null
      setName(found?.name ?? '')
      remember(found?.name ?? null)
    },
    [members],
  )

  const me = useMemo(
    () => (name === '' ? null : (members?.find((m) => same(m.name, name)) ?? null)),
    [members, name],
  )

  const value = useMemo<TeamState>(() => ({ members, me, pick, reload }), [members, me, pick, reload])
  return <TeamContext.Provider value={value}>{children}</TeamContext.Provider>
}
