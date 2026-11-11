import { createContext, useContext } from 'react'

// The posting the job and shortlist screens work on. It is kept for the
// open tab (sessionStorage), so a reload does not lose it.
export interface PostingState {
  postingId: string | null
  setPostingId: (id: string | null) => void
}

export const PostingContext = createContext<PostingState | null>(null)

export function usePosting(): PostingState {
  const value = useContext(PostingContext)
  if (value === null) throw new Error('usePosting needs a PostingProvider')
  return value
}
