import type { CvSummary, IdentityStatus } from '../api/client'

// The order of the pool's table: a column and a direction, chosen by a click
// on a header. The candidate code is not one of them: it is random and says
// nothing.
export type SortKey = 'added' | 'size' | 'source' | 'identity'
export type Sort = { key: SortKey; dir: 'asc' | 'desc' }

// Newest first: a person who just added CVs looks for them at the top.
export const DEFAULT_SORT: Sort = { key: 'added', dir: 'desc' }

// The first click on Identity brings the CVs that wait for a person to the
// top: uncertain, then guessed, then confirmed.
const IDENTITY_RANK: Record<IdentityStatus, number> = { uncertain: 0, guessed: 1, confirmed: 2 }

// The moment a CV first came into the pool: the earliest of its notes of
// origin. null for a CV from before the notes were kept.
export function addedAt(cv: CvSummary): string | null {
  const times = cv.origins.map((origin) => origin.added_at).filter((at) => at !== '')
  if (times.length === 0) return null
  return times.reduce((first, at) => (Date.parse(at) < Date.parse(first) ? at : first))
}

// What a second click does: ascending, then descending, then back to the
// default. On "added" the default is its own descending order, so a click
// there only turns between oldest and newest first.
export function nextSort(now: Sort, key: SortKey): Sort {
  if (now.key !== key) return { key, dir: 'asc' }
  if (key === 'added') return now.dir === 'asc' ? DEFAULT_SORT : { key, dir: 'asc' }
  return now.dir === 'asc' ? { key, dir: 'desc' } : DEFAULT_SORT
}

// An applicant before a CV a recruiter added; a CV with no note last.
function sourceRank(cv: CvSummary): number {
  if (cv.origins.some((origin) => origin.source === 'application')) return 0
  return cv.origins.length > 0 ? 1 : 2
}

function time(cv: CvSummary): number | null {
  const at = addedAt(cv)
  return at === null ? null : Date.parse(at)
}

// Newest first, a CV with no date after every dated one: the tie-break of
// every column.
function newestFirst(a: CvSummary, b: CvSummary): number {
  const ta = time(a)
  const tb = time(b)
  if (ta === null || tb === null) return ta === tb ? 0 : ta === null ? 1 : -1
  return tb - ta
}

function compare(sort: Sort, a: CvSummary, b: CvSummary): number {
  const sign = sort.dir === 'asc' ? 1 : -1
  switch (sort.key) {
    case 'added': {
      // A CV with no date stays at the bottom in both directions.
      const ta = time(a)
      const tb = time(b)
      if (ta === null || tb === null) return ta === tb ? 0 : ta === null ? 1 : -1
      return (ta - tb) * sign
    }
    case 'size':
      return (a.characters - b.characters) * sign
    case 'source':
      return (sourceRank(a) - sourceRank(b)) * sign
    case 'identity':
      return (
        (IDENTITY_RANK[a.identity ?? 'guessed'] - IDENTITY_RANK[b.identity ?? 'guessed']) * sign
      )
  }
}

// The rows to show: those whose code holds what was typed (any case, with or
// without the "C-"), in the order chosen. The list given is not changed.
export function shownRows(cvs: readonly CvSummary[], sort: Sort, query: string): CvSummary[] {
  const wanted = query.trim().toUpperCase()
  const kept =
    wanted === '' ? [...cvs] : cvs.filter((cv) => cv.pseudonym.toUpperCase().includes(wanted))
  return kept.sort((a, b) => compare(sort, a, b) || newestFirst(a, b))
}
