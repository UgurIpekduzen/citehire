import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react'
import { PostingContext, type PostingState, type ShortlistSnapshot, type Snapshots } from './context'

export const POSTING_STORAGE_KEY = 'citehire.posting'

function read(): string | null {
  try {
    return window.sessionStorage.getItem(POSTING_STORAGE_KEY)
  } catch {
    return null
  }
}

function write(id: string | null): void {
  try {
    if (id === null) window.sessionStorage.removeItem(POSTING_STORAGE_KEY)
    else window.sessionStorage.setItem(POSTING_STORAGE_KEY, id)
  } catch {
    // Storage closed: the choice holds until the page is reloaded.
  }
}

export function PostingProvider({
  children,
  initial,
}: {
  children: ReactNode
  initial?: string | null
}) {
  const [postingId, setId] = useState<string | null>(() =>
    initial !== undefined ? initial : read(),
  )
  const setPostingId = useCallback((id: string | null) => {
    setId(id)
    write(id)
  }, [])
  // A plain map in a ref: a screen reads it when it opens, and nothing has to
  // draw again when it changes.
  const kept = useRef(new Map<string, ShortlistSnapshot>())
  const snapshots = useMemo<Snapshots>(
    () => ({
      get: (id) => kept.current.get(id),
      set: (snapshot) => void kept.current.set(snapshot.postingId, snapshot),
      forget: (id) => void kept.current.delete(id),
    }),
    [],
  )
  const value = useMemo<PostingState>(
    () => ({ postingId, setPostingId, snapshots }),
    [postingId, setPostingId, snapshots],
  )
  return <PostingContext.Provider value={value}>{children}</PostingContext.Provider>
}
