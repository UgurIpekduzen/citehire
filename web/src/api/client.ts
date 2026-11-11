// The API of the interface: the same shapes src/api/schemas.py answers.
// Nothing here knows an identity: a CV is a pseudonym and its content with
// the identity taken out.

export const API_URL: string =
  import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

export interface CvSummary {
  pseudonym: string
  characters: number
}

export interface CvContent {
  pseudonym: string
  content: string
}

export interface CvCreated {
  pseudonym: string
}

export type Importance = 'required' | 'preferred'

export interface Requirement {
  skill: string
  importance: Importance
  min_years: number | null
  quote: string
}

export interface Excluded {
  skill: string
  categories: string[]
  quote: string
}

export interface Dropped {
  skill: string
  reason: string
}

export interface Weights {
  required: number
  preferred: number
}

export interface Posting {
  posting_id: string
  title: string | null
  text: string
  requirements: Requirement[]
  excluded: Excluded[]
  dropped: Dropped[]
  approved: boolean
  weights: Weights
}

export interface PostingSummary {
  posting_id: string
  title: string | null
  requirements: number
  approved: boolean
}

// A requirement as a person confirms it; one they add has no quote.
export interface RequirementInput {
  skill: string
  importance: Importance
  min_years: number | null
  quote?: string | null
}

export type Status = 'met' | 'partial' | 'not_met' | 'unknown'

export interface Judgement {
  skill: string
  importance: Importance
  status: Status
  quote: string
  note: string
}

export interface RankedCandidate {
  rank: number
  pseudonym: string
  score: number
  coverage: number
  similarity: number
  judgements: Judgement[]
}

export interface Ranking {
  posting_id: string
  candidates: RankedCandidate[]
}

// The server did not answer at all (status 0), or answered with an error.
export class ApiError extends Error {
  readonly status: number
  readonly detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }

  get unreachable(): boolean {
    return this.status === 0
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, init)
  } catch {
    throw new ApiError(0, 'network')
  }
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      // The body was not JSON; the status text will do.
    }
    throw new ApiError(response.status, detail)
  }
  return (await response.json()) as T
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  listPostings: () => request<PostingSummary[]>('/postings'),
  readPosting: (id: string) =>
    request<Posting>(`/postings/${encodeURIComponent(id)}`),
  uploadPosting: (text: string) => request<Posting>('/postings', json('POST', { text })),
  confirmRequirements: (id: string, requirements: RequirementInput[]) =>
    request<Posting>(
      `/postings/${encodeURIComponent(id)}/requirements`,
      json('PUT', { requirements }),
    ),
  readRanking: (id: string) =>
    request<Ranking>(`/postings/${encodeURIComponent(id)}/ranking`),
  listCvs: () => request<CvSummary[]>('/cvs'),
  readCv: (pseudonym: string) =>
    request<CvContent>(`/cvs/${encodeURIComponent(pseudonym)}`),
  uploadCv: (text: string) => request<CvCreated>('/cvs', json('POST', { text })),
}

export type Api = typeof api

// The API refuses a text longer than this (MAX_TEXT_CHARS in schemas.py).
export const MAX_TEXT_CHARS = 20_000
