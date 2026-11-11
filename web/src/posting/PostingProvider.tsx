import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { PostingContext, type PostingState } from './context'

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
  const value = useMemo<PostingState>(
    () => ({ postingId, setPostingId }),
    [postingId, setPostingId],
  )
  return <PostingContext.Provider value={value}>{children}</PostingContext.Provider>
}
