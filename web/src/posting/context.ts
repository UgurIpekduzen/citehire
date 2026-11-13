import { createContext, useContext } from 'react'
import type { Posting, Ranking } from '../api/client'

// The posting the job and shortlist screens work on. It is kept for the
// open tab (sessionStorage), so a reload does not lose it.
export interface PostingState {
  postingId: string | null
  setPostingId: (id: string | null) => void
  // The last shortlist read for each posting, kept while the page is open so
  // coming back to the screen shows it at once (and then refreshes it).
  snapshots: Snapshots
}

// What the shortlist screen shows for one posting.
export interface ShortlistSnapshot {
  postingId: string
  posting: Posting
  ranking: Ranking
  // Length of the read that produced it, for the line "how we found this".
  seconds: number
}

export interface Snapshots {
  get: (postingId: string) => ShortlistSnapshot | undefined
  set: (snapshot: ShortlistSnapshot) => void
  // Drop one posting's snapshot: its requirements changed, so what was read
  // is no longer an answer to the same question.
  forget: (postingId: string) => void
}

export const PostingContext = createContext<PostingState | null>(null)

export function usePosting(): PostingState {
  const value = useContext(PostingContext)
  if (value === null) throw new Error('usePosting needs a PostingProvider')
  return value
}
