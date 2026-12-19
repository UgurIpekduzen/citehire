// The API of the interface: the same shapes src/api/schemas.py answers.
// Nothing here knows an identity: a CV is a pseudonym and its content with
// the identity taken out.

export const API_URL: string =
  import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000'

// One way a CV came into the pool: a recruiter added it, or the person
// applied to a posting (posting_id; '' for a recruiter's CV).
export interface Origin {
  source: 'recruiter' | 'application'
  posting_id: string
  added_at: string
  // The version of the consent text an applicant agreed to ('' for a
  // recruiter's CV).
  consent: string
}

export interface CvSummary {
  pseudonym: string
  characters: number
  origins: Origin[]
  identity?: IdentityStatus
  // The reading model left a part of the file out.
  partly_read?: boolean
  // A range of dates stands apart from every job: a job's years may be unknown.
  dates_apart?: boolean
  // An application brought a newer CV that waits for a person to take it or
  // turn it down; the CV ranked is still the kept one.
  pending_cv?: boolean
}

// A newer CV next to the kept one, both without identity (token).
export interface PendingCv {
  pseudonym: string
  content: string
  newer: string
  posting_id: string
  received_at: string
}

// How far the separation of a CV's identity can be trusted. An "uncertain"
// CV is not ranked or asked about until someone types its identity.
export type IdentityStatus = 'confirmed' | 'guessed' | 'uncertain'

// What an erasure removed; no identity value comes back.
export interface Erasure {
  pseudonym: string
  cv_removed: boolean
  identity_removed: boolean
  requests_closed: number
}

export interface IdentityInput {
  name: string
  email: string
  phone: string
}

export const NO_IDENTITY: IdentityInput = { name: '', email: '', phone: '' }

// The typed parts as headers, percent-encoded: never in an address, which
// servers write to their logs.
function identityHeaders(identity?: IdentityInput): Record<string, string> {
  const named = [
    ['X-Candidate-Name', identity?.name],
    ['X-Candidate-Email', identity?.email],
    ['X-Candidate-Phone', identity?.phone],
  ] as const
  return Object.fromEntries(
    named.flatMap(([header, value]) =>
      value?.trim() ? [[header, encodeURIComponent(value.trim())]] : [],
    ),
  )
}

export interface CvContent {
  pseudonym: string
  content: string
}

// The other CVs of the pool whose text nearly matches one CV.
export interface SameCvs {
  pseudonym: string
  same_as: string[]
}

// "added": a new person; "unchanged": the same person with the same CV was
// already in the pool; "updated": the same person, the new text replaced the
// old one. The API also answers "kept" to an application, which this
// interface never sends (it adds a recruiter's CVs only): the newer text
// then waits (`pending_cv`).
export interface CvCreated {
  pseudonym: string
  status: 'added' | 'unchanged' | 'updated'
  identity?: IdentityStatus
  // For a file: the pages the reading model read.
  pages?: number
  // The reading model left a part of the file out.
  partly_read?: boolean
  // A range of dates stands apart from every job: a job's years may be unknown.
  dates_apart?: boolean
}

export type Importance = 'required' | 'preferred'

export interface Requirement {
  skill: string
  importance: Importance
  min_years: number | null
  quote: string
  // Requirements of one group are alternatives: one of them is enough.
  group?: string | null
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
  // The share of the score that comes from the similarity to the posting;
  // 0 means it is shown but does not count.
  similarity: number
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
  // Who read the posting just uploaded, and why the cloud was on and not
  // used.
  read_by?: 'local' | 'cloud'
  cloud_skipped?: 'paused' | 'identity' | 'unreachable' | 'answer' | null
}

// The choice to read postings with a cloud model; the key is never read.
export interface CloudState {
  enabled: boolean
  has_key: boolean
  model: string
  paused: boolean
}

// The install and the server of the optional name tagger.
export type TaggerStep = 'environment' | 'packages' | 'model'
export interface TaggerState {
  install: 'missing' | 'installing' | 'installed' | 'failed'
  step: TaggerStep | null
  steps: TaggerStep[]
  failure: 'uv' | 'disk' | TaggerStep | null
  enabled: boolean
  // The installation keeps it on: the page cannot turn it off.
  fixed: boolean
  server: 'off' | 'starting' | 'running' | 'stopped'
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
  group?: string | null
}

// A request to invite a candidate, or to move or cancel a sent invitation
// ("reschedule", "cancel"), and what became of it.
export interface Approval {
  // For an invitation closed because it was edited: the request that took
  // its place.
  replaced_by?: number | null
  id: number
  pseudonym: string
  action: string
  requested_by: string
  reason: string
  status: 'pending' | 'approved' | 'rejected'
  decided_by: string | null
  note: string | null
  starts_at: string
  minutes: number
  location: string
  language: string
  // The place is a room on our own meeting server: its address opens
  // nothing without a token (the host's comes from hostLink).
  own_server: boolean
  sent: boolean
  // For a reschedule or a cancel: the number of the interview it changes.
  parent_id: number | null
  requested_at: string
  decided_at: string | null
  completed_at: string | null
}

// The groups of the approval list, the ones a person still has to act on
// first.
// 'edited': closed because a person edited it, a new request took its place.
export type ApprovalState = 'pending' | 'approved' | 'sent' | 'rejected' | 'edited'
export type ApprovalFilter = ApprovalState | 'all'

// One page of the approval list, filtered and counted on the server
// (GET /approvals/page): the records are never deleted, so the queue does
// not read them all.
export interface ApprovalPage {
  // The filter the page was made for; the opening one when none was asked.
  state: ApprovalFilter
  items: Approval[]
  // Every request of the interviews on the page and of the one linked:
  // the steps of a request and the "cancelled later" mark need them.
  related: Approval[]
  // The request asked for by number when the page does not hold it.
  linked: Approval | null
  counts: Record<ApprovalState, number>
  // How many of each group the filter and the typed code give.
  groups: Record<ApprovalState, number>
  total: number
  // Requests of interviews cancelled more than hidden_days days ago.
  hidden: number
  hidden_days: number
  next_offset: number | null
}

export interface ApprovalPageQuery {
  state?: ApprovalFilter | null
  candidate?: string
  oldCancels?: boolean
  offset?: number
  limit?: number
  request?: number | null
}

// A sent invitation as it stands after the changes made to it. `open_change`
// is a reschedule or a cancel that waits for a decision or for sending.
// The hours an interview may be planned in (wall-clock HH:MM) and the
// offset of the server's clock from UTC.
export interface Schedule {
  work_start: string
  work_end: string
  lunch_start: string
  lunch_end: string
  // The zone's name; empty is the clock of the machine the server runs on.
  timezone: string
  // The working weekdays (Monday 1 to Sunday 7) and the special days.
  work_days: number[]
  special_days: SpecialDay[]
  offset: string
  offset_minutes: number
  // How many days ahead a new interview is suggested at the least.
  min_notice_days: number
  // The country whose official holidays count (two letters, TR or DE).
  country: string
  // Whether online meetings are on: our own meeting server is set.
  online_meetings?: boolean
}

// A holiday (no interviews) or a short day (it ends at `ends_at`, HH:MM).
export interface SpecialDay {
  day: string
  name: string
  kind: 'holiday' | 'short'
  ends_at: string | null
  // An official day is locked: it cannot be changed or removed.
  official: boolean
  // The English name of an official day; empty when there is none.
  name_en?: string
}

export type ScheduleInput = Pick<
  Schedule,
  'work_start' | 'work_end' | 'lunch_start' | 'lunch_end' | 'timezone' | 'work_days' | 'country'
>

export interface SuggestInput {
  starts_at: string
  minutes: number
  // The interview being moved: it may keep its own time.
  interview_id?: number
  // Nothing earlier than this many days from now (a new invitation).
  min_days?: number
}

export interface Interview {
  id: number
  pseudonym: string
  reason: string
  language: string
  starts_at: string
  minutes: number
  location: string
  // The place is a room on our own meeting server.
  own_server: boolean
  // When that room closes (ISO 8601): after it no link of the interview
  // opens the room. Null or absent for any other place.
  room_closes_at?: string | null
  state: 'scheduled' | 'cancelled'
  changes: number
  sent_at: string
  open_change: Approval | null
  // The posting the candidate is invited for and its job title (null for an
  // invitation made with no posting, or a posting with no title).
  posting_id: string | null
  posting_title: string | null
  // The candidate's name: not in the list's answer. The interviews screen
  // puts it here from listInterviewNames, for a scheduled interview only.
  name?: string
}

// The name of the candidate of a scheduled interview. The server gives only
// the name, only for a sent invitation, and writes down who it was shown to.
export interface ShownName {
  interview_id: number
  pseudonym: string
  name: string
}

// The link the host opens an interview's room with. It holds a token (a
// credential): it is asked for when needed and never kept or shown. The room
// opens and closes for a token at these times (UTC, ISO 8601).
export interface HostLink {
  url: string
  opens_at: string
  closes_at: string
}

export interface RescheduleInput {
  starts_at: string
  minutes: number
  location: string
  // With no place typed, the server makes a new online meeting address.
  online: boolean
  // Who asks: the role of the tab.
  requested_by?: string
}

export interface ApprovalInput {
  pseudonym: string
  reason: string
  starts_at: string
  minutes: number
  location: string
  // With no place typed, the server makes a new online meeting address.
  online: boolean
  language: string
  // Who asks: the role of the tab.
  requested_by?: string
  // The posting the candidate is invited for, when the card it came from
  // knew it.
  posting_id?: string
}

export interface Preview {
  subject: string
  body: string
  attachment: string
}

// One thing the audit of the records found. The sentence is written by the
// screen from the code; detail is the audit's own, in English.
export interface AuditFinding {
  severity: 'violation' | 'warning'
  code: string
  request_id: number | null
  pseudonym: string | null
  detail: string
}

// How far the download of one of the application's models got
// (`GET /models/pulls`); the total grows while the server names more parts.
export interface Pull {
  name: string
  state: 'idle' | 'queued' | 'pulling' | 'done' | 'failed'
  completed: number
  total: number
}

export type PullRole = 'model' | 'ocr' | 'embedding'

// The extraction measures (`GET /measures`): numbers only, never a
// posting's text. A group is a look, a layout or a posting.
export interface MeasureGroup {
  name: string
  extractions: number
  precision: number
  recall: number
}

export interface MeasureRun {
  when: string
  commit: string
  postings: number
  repeat: number
  precision: number
  recall: number
  importance: number
  years: number
  seconds: number
  groups: MeasureGroup[]
}

export interface MeasureMove {
  group: string
  metric: 'precision' | 'recall'
  before: number
  after: number
}

export interface MeasureSet {
  name: string
  startable: boolean
  runs: MeasureRun[]
  moved: MeasureMove[]
}

export interface MeasureRunState {
  state: 'idle' | 'running' | 'done' | 'failed' | 'stopped'
  set: string
  // `waiting`: the measure waits because a person's request uses the model.
  // In a run of every set, `current` is the set measured now and `index`
  // its place among `sets`.
  progress: {
    done: number
    total: number
    left: string
    waiting: boolean
    current?: string
    index?: number
    sets?: number
  } | null
}

// A run of the ranking (`match`) or fairness measure: numbers only, named by
// the measure that wrote them.
export interface CheckRun {
  when: string
  commit: string
  seconds: number
  numbers: Record<string, number>
}

export interface Check {
  name: CheckName
  runs: CheckRun[]
}

export interface Measures {
  run: MeasureRunState
  sets: MeasureSet[]
  checks: Check[]
  noise: number
  // False while the language model is not downloaded.
  model_ready: boolean
}

// How the latest uploaded postings were read (`GET /reading-signals`): sums
// for each reader, never text.
export interface ReaderSignals {
  read_by: 'local' | 'cloud'
  postings: number
  items: number
  dropped: number
  excluded: number
  long_names: number
  preferred: number
  groups: number
  empty: number
  no_preferred: number
  reviewed: number
  untouched: number
  removed: number
  added: number
  importance_changed: number
  years_changed: number
  ungrouped: number
}

export interface ReadingSignals {
  postings: number
  readers: ReaderSignals[]
  // Why a posting meant for the cloud was read locally, with how often.
  skipped: Record<string, number>
}

export type CheckName = 'match' | 'fairness'

export type MeasureName = 'dev' | 'general' | 'real' | 'layouts' | 'trends' | 'all' | CheckName

export type Pulls = Record<PullRole, Pull>

export interface AuditSummary {
  requests: number
  carried_out: number
  openings: number
  violations: number
  warnings: number
  unapproved: number
  // An older server sends none.
  findings?: AuditFinding[]
}

// One part of the system, as /health describes it. The facts are numbers
// and names; the sentences are written by the screen, in its language.
export interface HealthComponent {
  id: string
  kind: 'core' | 'optional'
  status: 'ok' | 'down' | 'locked'
  seconds: number | null
  facts: Record<string, string | number | boolean | null>
}

export interface StartupCheck {
  id: string
  // null: not known yet (the window cannot be read before a model is loaded).
  ok: boolean | null
  // In English, as the preflight prints it.
  detail: string
  // The values behind the detail, for writing it in the page's language;
  // an older server sends none.
  facts?: Record<string, string | number | null>
}

export interface Health {
  status: 'ok' | 'degraded' | 'down'
  checked_at: string
  mode: { data: string; cloud_paused: boolean }
  components: HealthComponent[]
  startup: StartupCheck[]
}

export type Status = 'met' | 'partial' | 'not_met' | 'unknown'

export interface Judgement {
  skill: string
  importance: Importance
  group?: string | null
  status: Status
  quote: string
  note: string
  // On the card only: a met whose quote stands in a list of skills alone.
  // The status stays; the card asks a person to look for a job that used it.
  list_only?: boolean
}

export interface YearsCheckInput {
  skill: string
  choice: 'met' | 'partial'
  decided_by: string
}

// A person set the candidate aside for this posting: no invitation now,
// kept for later. It changes no score or rank and sends nothing.
export interface Reserve {
  reserved_by: string
  reserved_at: string
  note: string
}

export interface RankedCandidate {
  rank: number
  pseudonym: string
  score: number
  coverage: number
  similarity: number
  // True when this person applied to the posting.
  applied: boolean
  // Scored on a CV whose file was read only in part.
  partly_read?: boolean
  // Scored on a CV with a range of dates apart from every job.
  dates_apart?: boolean
  // The pseudonym of the CV this one repeats; empty when it repeats none.
  duplicate_of?: string
  // Set when the candidate is on this posting's reserves.
  reserve?: Reserve | null
  judgements: Judgement[]
}

export interface Counts {
  met: number
  partial: number
  not_met: number
  unknown: number
}

export interface Card {
  posting_id: string
  title: string | null
  pseudonym: string
  rank: number
  pool_size: number
  score: number
  coverage: number
  similarity: number
  counts: Counts
  items: Judgement[]
  // A range of dates stands apart from every job: a requirement of years may
  // be unknown for that reason, so a person reads the years in the CV.
  dates_apart?: boolean
  // A newer CV of this person waits for a person; the card is the kept one's.
  pending_cv?: boolean
  // The pseudonym of the CV this one repeats; empty when it repeats none.
  duplicate_of?: string
  // Where the CV states a protected category the judge did not read: start
  // and end in characters of the CV text, and the categories.
  left_out?: [number, number][]
  left_out_categories?: string[]
  // Set when the candidate is on this posting's reserves.
  reserve?: Reserve | null
}

// What a card does not say about how it was decided. A request carries no
// place, reason or note: free text stays out of a file made to be handed on.
export interface RecordAnswer {
  skill: string
  choice: 'met' | 'partial'
  decided_by: string
  decided_at: string
}

export interface RecordRequest {
  id: number
  action: 'invitation' | 'reschedule' | 'cancel'
  status: 'pending' | 'approved' | 'rejected'
  requested_by: string
  requested_at: string
  decided_by: string | null
  decided_at: string | null
  completed_at: string | null
  starts_at: string
  parent_id?: number | null
}

export interface EvaluationRecord {
  // The model, its pinned digest and the version of the judging rules.
  judge: string
  checks: RecordAnswer[]
  requests: RecordRequest[]
}

// The reply to a question about one candidate. A yes or a no always comes
// with a quote of the CV; the API turns any other claim into "unknown".
export type AnswerKind = 'yes' | 'no' | 'unknown' | 'refuse'

export interface Answer {
  pseudonym: string
  question: string
  answer: AnswerKind
  evidence: string
  reason: string | null
}

export interface Ranking {
  posting_id: string
  // How many people in the pool applied to this posting.
  applicants: number
  candidates: RankedCandidate[]
}

// How many CVs of the pool are judged for a posting (the ranking itself is
// still running when this is read).
export interface BestSoFar {
  pseudonym: string
  score: number
  met: number
  total: number
}

export interface Progress {
  posting_id: string
  done: number
  total: number
  // Ranked among the CVs judged so far only: provisional.
  best: BestSoFar[]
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

// The API token of the approval endpoints. It is kept here, in memory, for
// the calls that need it only: it is never put in an address, in a message
// or in the page, and no other call carries it. Those calls are the approval
// endpoints, the typed identity and the newer CV that waits
// for a person, and the ones of the schedule that change something or ask
// for a free time (the reading of the schedule is open and goes without it).
let authToken: string | null = null

export function setAuthToken(token: string | null): void {
  authToken = token
}

// Whether the API asks for the token on this call.
function needsToken(path: string, init?: RequestInit): boolean {
  if (path.startsWith('/approvals')) return true
  if (path.startsWith('/measures')) return true
  if (path.startsWith('/reading-signals')) return true
  // Whether the choice is on can be read by anyone; changing it cannot.
  if (path.startsWith('/cloud-reading') && (init?.method ?? 'GET') !== 'GET') return true
  if (path.startsWith('/tagger')) return true
  // Starting a model download needs it, reading how far one got does not.
  if (path.startsWith('/models/') && init?.method === 'POST') return true
  // Asked for only while the posting is read in the cloud, sent whenever
  // there is one.
  if (path === '/postings' && init?.method === 'POST') return true
  if (path.startsWith('/postings/') && path.endsWith('/checks')) return true
  if (path.startsWith('/postings/') && path.endsWith('/reserve')) return true
  if (path.startsWith('/postings/') && path.endsWith('/record')) return true
  if (path.startsWith('/cvs/') && path.endsWith('/identity')) return true
  if (path.startsWith('/cvs/') && path.endsWith('/pending')) return true
  // Erasing a candidate; the address carries who erases as a query.
  if (path.startsWith('/cvs/') && init?.method === 'DELETE') return true
  return path.startsWith('/schedule') && (init?.method ?? 'GET') !== 'GET'
}

function withToken(path: string, init?: RequestInit): RequestInit | undefined {
  if (authToken === null || !needsToken(path, init)) return init
  return {
    ...init,
    headers: { ...(init?.headers as Record<string, string>), Authorization: `Bearer ${authToken}` },
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, withToken(path, init))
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
  // With applicantsOnly the list is cut to the people who applied.
  readRanking: (id: string, applicantsOnly = false) =>
    request<Ranking>(
      `/postings/${encodeURIComponent(id)}/ranking${applicantsOnly ? '?applicants_only=true' : ''}`,
    ),
  readProgress: (id: string) =>
    request<Progress>(`/postings/${encodeURIComponent(id)}/progress`),
  readCard: (id: string, pseudonym: string, applicantsOnly = false) =>
    request<Card>(
      `/postings/${encodeURIComponent(id)}/candidates/${encodeURIComponent(pseudonym)}/card${applicantsOnly ? '?applicants_only=true' : ''}`,
    ),
  askQuestion: (id: string, pseudonym: string, question: string) =>
    request<Answer>(
      `/postings/${encodeURIComponent(id)}/candidates/${encodeURIComponent(pseudonym)}/questions`,
      json('POST', { question }),
    ),
  checkYears: (id: string, pseudonym: string, input: YearsCheckInput) =>
    request<{ skill: string; choice: string }>(
      `/postings/${encodeURIComponent(id)}/candidates/${encodeURIComponent(pseudonym)}/checks`,
      json('POST', input),
    ),
  // Set a candidate aside for a posting; `reservedBy` is the role of the
  // tab, the note is optional.
  putReserve: (id: string, pseudonym: string, reservedBy: string, note: string) =>
    request<Reserve>(
      `/postings/${encodeURIComponent(id)}/candidates/${encodeURIComponent(pseudonym)}/reserve`,
      json('PUT', { reserved_by: reservedBy, note }),
    ),
  removeReserve: (id: string, pseudonym: string) =>
    request<{ pseudonym: string; removed: boolean }>(
      `/postings/${encodeURIComponent(id)}/candidates/${encodeURIComponent(pseudonym)}/reserve`,
      { method: 'DELETE' },
    ),
  readHealth: () => request<Health>('/health'),
  readPulls: () => request<Pulls>('/models/pulls'),
  // Start downloading a model of the configuration; the role, never a name.
  startPull: (role: PullRole) => request<Pull>(`/models/${role}/pull`, { method: 'POST' }),
  readMeasures: () => request<Measures>('/measures'),

  readSignals: () => request<ReadingSignals>('/reading-signals'),
  // Start the measure of one set (or `all`) on the local model; the name, never an
  // argument. The answer is the run that now goes on.
  startMeasure: (name: MeasureName) =>
    request<MeasureRunState>(`/measures/${name}/start`, { method: 'POST' }),
  // End the measure that runs now; the answer is the run's state.
  stopMeasure: () => request<MeasureRunState>('/measures/stop', { method: 'POST' }),
  readCloud: () => request<CloudState>('/cloud-reading'),
  saveCloud: (change: { enabled?: boolean; key?: string }) =>
    request<CloudState>('/cloud-reading', json('PUT', change)),
  readTagger: () => request<TaggerState>('/tagger'),
  installTagger: () => request<TaggerState>('/tagger/install', { method: 'POST' }),
  switchTagger: (enabled: boolean) => request<TaggerState>('/tagger', json('PUT', { enabled })),
  // Erase the key, which turns the choice off.
  forgetCloudKey: () => request<CloudState>('/cloud-reading/key', { method: 'DELETE' }),
  listApprovals: () => request<Approval[]>('/approvals'),
  readRecord: (id: string, pseudonym: string) =>
    request<EvaluationRecord>(
      `/postings/${encodeURIComponent(id)}/candidates/${encodeURIComponent(pseudonym)}/record`,
    ),
  pageApprovals: (query: ApprovalPageQuery) => {
    const params = new URLSearchParams()
    if (query.state) params.set('state', query.state)
    if (query.candidate) params.set('candidate', query.candidate)
    if (query.oldCancels) params.set('old_cancels', 'true')
    if (query.offset) params.set('offset', String(query.offset))
    if (query.limit) params.set('limit', String(query.limit))
    if (query.request) params.set('request', String(query.request))
    return request<ApprovalPage>(`/approvals/page?${params.toString()}`)
  },
  requestApproval: (input: ApprovalInput) =>
    request<Approval>('/approvals', json('POST', input)),
  readPreview: (id: number) => request<Preview>(`/approvals/${id}/preview`),
  decide: (id: number, approve: boolean, approver: string, note: string) =>
    request<Approval>(`/approvals/${id}/decision`, json('POST', { approve, approver, note })),
  sendInvitation: (id: number) =>
    request<Approval>(`/approvals/${id}/send`, { method: 'POST' }),
  readAudit: () => request<AuditSummary>('/approvals/audit'),
  suggestSlot: (input: SuggestInput) =>
    request<{ starts_at: string | null }>('/schedule/suggest', json('POST', input)),
  readSchedule: () => request<Schedule>('/schedule'),
  saveSchedule: (input: ScheduleInput) => request<Schedule>('/schedule', json('PUT', input)),
  putSpecialDay: (input: SpecialDay) => request<Schedule>('/schedule/days', json('PUT', input)),
  deleteSpecialDay: (day: string) => request<Schedule>(`/schedule/days/${day}`, { method: 'DELETE' }),
  listInterviews: () => request<Interview[]>('/approvals/interviews'),
  listInterviewNames: (shownTo: string) =>
    request<ShownName[]>(`/approvals/interviews/names?shown_to=${encodeURIComponent(shownTo)}`),
  hostLink: (id: number) => request<HostLink>(`/approvals/interviews/${id}/host-link`),
  requestReschedule: (id: number, input: RescheduleInput) =>
    request<Approval>(`/approvals/interviews/${id}/reschedule`, json('POST', input)),
  // Changes an invitation that waits: the server closes it and answers the
  // new request that waits in its place.
  reviseRequest: (id: number, input: RescheduleInput) =>
    request<Approval>(`/approvals/${id}/revise`, json('POST', input)),
  requestCancel: (id: number, requestedBy?: string) =>
    request<Approval>(
      `/approvals/interviews/${id}/cancel`,
      json('POST', requestedBy ? { requested_by: requestedBy } : {}),
    ),
  listCvs: () => request<CvSummary[]>('/cvs'),
  readCv: (pseudonym: string) =>
    request<CvContent>(`/cvs/${encodeURIComponent(pseudonym)}`),
  readSameCvs: (pseudonym: string) =>
    request<SameCvs>(`/cvs/${encodeURIComponent(pseudonym)}/same`),
  // The body is the file itself, sent with its type: a page of another site
  // cannot send that without asking first.
  uploadCvFile: (file: File, identity?: IdentityInput) =>
    request<CvCreated>('/cvs/file', {
      method: 'POST',
      headers: { 'Content-Type': file.type, ...identityHeaders(identity) },
      body: file,
    }),
  confirmIdentity: (pseudonym: string, identity: IdentityInput) =>
    request<{ pseudonym: string; identity: IdentityStatus }>(
      `/cvs/${encodeURIComponent(pseudonym)}/identity`,
      json('POST', identity),
    ),
  // Erase a candidate for good: the CV, its judgements and the identity
  // record; requests not yet carried out are closed. `erasedBy` is the role
  // of the tab.
  eraseCv: (pseudonym: string, erasedBy: string) =>
    request<Erasure>(
      `/cvs/${encodeURIComponent(pseudonym)}?erased_by=${encodeURIComponent(erasedBy)}`,
      { method: 'DELETE' },
    ),
  readPendingCv: (pseudonym: string) =>
    request<PendingCv>(`/cvs/${encodeURIComponent(pseudonym)}/pending`),
  // take: the newer text replaces the kept CV; otherwise it is forgotten.
  decidePendingCv: (pseudonym: string, take: boolean) =>
    request<{ pseudonym: string; taken: boolean }>(
      `/cvs/${encodeURIComponent(pseudonym)}/pending`,
      json('POST', { take }),
    ),
}

export type Api = typeof api

// The API refuses a text longer than this (MAX_TEXT_CHARS in schemas.py).
export const MAX_TEXT_CHARS = 20_000
