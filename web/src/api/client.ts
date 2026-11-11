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

export const api = {
  listCvs: () => request<CvSummary[]>('/cvs'),
  readCv: (pseudonym: string) =>
    request<CvContent>(`/cvs/${encodeURIComponent(pseudonym)}`),
  uploadCv: (text: string) =>
    request<CvCreated>('/cvs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    }),
}

export type Api = typeof api

// The API refuses a text longer than this (MAX_TEXT_CHARS in schemas.py).
export const MAX_TEXT_CHARS = 20_000
