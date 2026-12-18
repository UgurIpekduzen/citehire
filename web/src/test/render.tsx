import { render, waitFor, within as inside } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import {
  ApiError,
  type Answer,
  type Api,
  type Approval,
  type ApprovalInput,
  type ApprovalPage,
  type ApprovalPageQuery,
  type HostLink,
  type Interview,
  type RescheduleInput,
  type Schedule,
  type ScheduleInput,
  type ShownName,
  type SpecialDay,
  type SuggestInput,
  type AuditSummary,
  type Card,
  type CvCreated,
  type Health,
  type CvContent,
  type SameCvs,
  type PendingCv,
  type CvSummary,
  type Erasure,
  type IdentityInput,
  type IdentityStatus,
  type Origin,
  type Posting,
  type PostingSummary,
  type Preview,
  type Progress,
  type Pull,
  type CloudState,
  type TaggerState,
  type MeasureName,
  type MeasureRunState,
  type Measures,
  type ReadingSignals,
  type PullRole,
  type Pulls,
  type Ranking,
  type RequirementInput,
  type EvaluationRecord,
} from '../api/client'
import { I18nProvider } from '../i18n/I18nProvider'
import { offsetText } from '../lib/week'
import { parseDay } from '../lib/dates'
import { pageOf } from './approvalPage'
import type { Lang } from '../i18n/lang'
import { ApiContext } from '../api/context'
import { AuthProvider } from '../auth/AuthProvider'
import { PostingProvider } from '../posting/PostingProvider'
import { RoleProvider } from '../role/RoleProvider'
import type { Role } from '../role/context'
import { ThemeProvider } from '../theme/ThemeProvider'

// The element whose tip (the `data-tip` text the themed tooltip shows) is
// exactly the text, in the page or in a part of it; it throws when there is
// none, as getByTitle did for the browser's own tip.
export function getByTip(text: string, within: ParentNode = document): HTMLElement {
  const found = [...within.querySelectorAll<HTMLElement>('[data-tip]')].find((e) => e.dataset.tip === text)
  if (!found) throw new Error(`No element with the tip: ${text}`)
  return found
}

// getByTip, waiting for the element as findByTitle did.
export function findByTip(text: string, within: ParentNode = document): Promise<HTMLElement> {
  return waitFor(() => getByTip(text, within))
}

// The start a form's two boxes hold (the day and the time under the name
// Start, on an English screen), as YYYY-MM-DDTHH:MM.
export function startOf(form: HTMLElement): string {
  const group = inside(form).getByRole('group', { name: 'Start' })
  const day = parseDay((inside(group).getByLabelText('Date') as HTMLInputElement).value, 'en')
  const time = (inside(group).getByLabelText('Time') as HTMLInputElement).value
  return `${day}T${time}`
}

export function renderWithProviders(
  ui: ReactElement,
  {
    lang = 'en',
    route = '/',
    posting = null,
    token = 'a-token',
    role = 'recruiter',
    api,
  }: {
    lang?: Lang
    route?: string
    posting?: string | null
    token?: string | null
    // The role of the tab; null shows the choice screen.
    role?: Role | null
    api?: Api
  } = {},
) {
  const tree = (
    <ThemeProvider>
      <I18nProvider initial={lang}>
        <PostingProvider initial={posting}>
          <AuthProvider initial={token}>
            <RoleProvider initial={role}>
              <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
            </RoleProvider>
          </AuthProvider>
        </PostingProvider>
      </I18nProvider>
    </ThemeProvider>
  )
  return render(api ? <ApiContext.Provider value={api}>{tree}</ApiContext.Provider> : tree)
}

// What /health says when everything is up.
export const HEALTHY: Health = {
  status: 'ok',
  checked_at: '2026-11-12T11:05:12+00:00',
  mode: { data: 'demo', cloud_paused: false },
  components: [
    { id: 'api', kind: 'core', status: 'ok', seconds: 0, facts: {} },
    {
      id: 'model',
      kind: 'core',
      status: 'ok',
      seconds: 0.02,
      facts: { name: 'qwen3:8b', pulled: true, loaded: true, context: 8192, vram_mib: 9626 },
    },
    { id: 'ocr', kind: 'core', status: 'ok', seconds: null, facts: { name: 'deepseek-ocr', pulled: true } },
    { id: 'profiles', kind: 'core', status: 'ok', seconds: null, facts: { postings: 2, cvs: 7 } },
    { id: 'identity', kind: 'core', status: 'locked', seconds: null, facts: { records: 7 } },
    { id: 'tools', kind: 'core', status: 'ok', seconds: null, facts: { tools: 5 } },
    { id: 'mail', kind: 'optional', status: 'ok', seconds: 0.003, facts: { web: true } },
    { id: 'traces', kind: 'optional', status: 'ok', seconds: 0.029, facts: {} },
    {
      id: 'retrieval',
      kind: 'optional',
      status: 'ok',
      seconds: null,
      facts: { name: 'intfloat/multilingual-e5-small', state: 'ready', pulled: true },
    },
  ],
  startup: [
    { id: 'ollama_version', ok: true, detail: 'running 0.24.0, pinned 0.24.0' },
    { id: 'model_digest', ok: true, detail: 'matches the pinned build' },
    { id: 'context_window', ok: true, detail: 'server reports 8192, configured 8192' },
    { id: 'data_mode', ok: true, detail: 'demo' },
    { id: 'retrieval_model', ok: true, detail: 'retrieval model ready', facts: { state: 'ready' } },
  ],
}

// An API in memory that does what the real one does to a CV: it takes the
// identity lines out and answers with a pseudonym.
export class FakeApi implements Api {
  readonly uploads: string[] = []
  readonly postingUploads: string[] = []
  readonly confirmed: RequirementInput[][] = []
  // What the fake "model" finds in a posting, and what it leaves out.
  extracted: Posting['requirements'] = [
    { skill: 'Python', importance: 'required', min_years: 3, quote: 'Python, 3 years' },
    { skill: 'SQL', importance: 'required', min_years: null, quote: 'SQL' },
    { skill: 'Docker', importance: 'preferred', min_years: null, quote: 'Docker' },
  ]
  excluded: Posting['excluded'] = []
  dropped: Posting['dropped'] = []
  ranking: Ranking['candidates'] = []
  readonly questions: string[] = []
  // What the fake agent answers to a question.
  answer: Pick<Answer, 'answer' | 'evidence' | 'reason'> = {
    answer: 'unknown',
    evidence: '',
    reason: null,
  }
  askFails = false
  // Set to keep an answer back until the promise settles.
  askHold: Promise<void> | null = null
  // The approval endpoints: what they do to a request, as the real ones do.
  readonly approvals: Approval[] = []
  readonly decisions: [number, boolean, string][] = []
  readonly sends: number[] = []
  unauthorized = false
  health: Health = HEALTHY
  sendFails = false
  private readonly postings = new Map<string, Posting>()
  failFrom: number | null = null
  unreachable = false
  private readonly cvs = new Map<string, string>()
  // The near copies each CV has in the pool, as GET /cvs/{pseudonym}/same.
  readonly sameCvs = new Map<string, string[]>()

  private check() {
    if (this.unreachable) throw new ApiError(0, 'network')
  }

  async listPostings(): Promise<PostingSummary[]> {
    this.check()
    return [...this.postings.values()].map((p) => ({
      posting_id: p.posting_id,
      title: p.title,
      requirements: p.requirements.length,
      approved: p.approved,
    }))
  }

  async readPosting(id: string): Promise<Posting> {
    this.check()
    const found = this.postings.get(id)
    if (found === undefined) throw new ApiError(404, 'no posting with this id')
    return found
  }

  async uploadPosting(text: string): Promise<Posting> {
    this.check()
    this.postingUploads.push(text)
    const posting: Posting = {
      posting_id: `P-${this.postings.size + 1}`,
      title: 'Backend Engineer',
      text,
      requirements: this.extracted,
      excluded: this.excluded,
      dropped: this.dropped,
      approved: false,
      weights: { required: 2, preferred: 1, similarity: 0 },
      read_by: this.cloud.enabled && this.cloudSkipped === null ? 'cloud' : 'local',
      cloud_skipped: this.cloud.enabled ? this.cloudSkipped : null,
    }
    this.postings.set(posting.posting_id, posting)
    return posting
  }

  // The cloud reading of postings: off and with no key until a test or the
  // page changes it.
  cloud: CloudState = { enabled: false, has_key: false, model: 'gpt-test', paused: false }
  cloudSkipped: NonNullable<Posting['cloud_skipped']> | null = null
  cloudChanges: { enabled?: boolean; key?: string }[] = []

  async readCloud(): Promise<CloudState> {
    this.check()
    return { ...this.cloud }
  }

  async saveCloud(change: { enabled?: boolean; key?: string }): Promise<CloudState> {
    this.guard()
    this.cloudChanges.push(change)
    if (change.key !== undefined) this.cloud.has_key = true
    if (change.enabled !== undefined) this.cloud.enabled = change.enabled
    return { ...this.cloud }
  }

  // The name tagger: an application without its setup until a test sets one.
  tagger: TaggerState | null = null
  taggerCalls: string[] = []

  async readTagger(): Promise<TaggerState> {
    if (this.unauthorized) throw new ApiError(401, 'the approval endpoints need the API token')
    if (this.tagger === null) throw new ApiError(404, 'this application has no tagger setup')
    return { ...this.tagger }
  }

  async installTagger(): Promise<TaggerState> {
    this.taggerCalls.push('install')
    this.tagger = { ...this.tagger!, install: 'installing', step: 'environment' }
    return { ...this.tagger }
  }

  async switchTagger(enabled: boolean): Promise<TaggerState> {
    this.taggerCalls.push(enabled ? 'on' : 'off')
    this.tagger = { ...this.tagger!, enabled, server: enabled ? 'starting' : 'off' }
    return { ...this.tagger }
  }

  async forgetCloudKey(): Promise<CloudState> {
    this.guard()
    this.cloud = { ...this.cloud, enabled: false, has_key: false }
    return { ...this.cloud }
  }

  async confirmRequirements(id: string, items: RequirementInput[]): Promise<Posting> {
    this.check()
    this.confirmed.push(items)
    const found = await this.readPosting(id)
    const refused = items.find((i) => /\bmale\b/i.test(i.skill))
    if (refused) {
      throw new ApiError(422, `'${refused.skill}' touches a protected attribute (gender)`)
    }
    const next: Posting = {
      ...found,
      approved: true,
      requirements: items.map((i) => ({
        skill: i.skill,
        importance: i.importance,
        min_years: i.min_years,
        quote: i.quote ?? i.skill,
        ...(i.group ? { group: i.group } : {}),
      })),
    }
    this.postings.set(id, next)
    return next
  }

  async readRanking(id: string, applicantsOnly = false): Promise<Ranking> {
    this.check()
    await this.readPosting(id)
    const applicants = this.ranking.filter((c) => c.applied).length
    const candidates = applicantsOnly ? this.ranking.filter((c) => c.applied) : this.ranking
    this.rankingReads.push(applicantsOnly)
    return { posting_id: id, applicants, candidates }
  }

  // Whether each read of the ranking was cut to the applicants.
  readonly rankingReads: boolean[] = []

  people = new Map<string, string>()

  // How each CV came in; a CV with no entry here is a recruiter's.
  origins = new Map<string, Origin[]>()

  progress: Omit<Progress, 'posting_id'> = { done: 0, total: 0, best: [] }

  async readProgress(id: string): Promise<Progress> {
    this.check()
    return { posting_id: id, ...this.progress }
  }

  // Whether each read of a card was in the list cut to the applicants.
  readonly cardReads: boolean[] = []
  // What the card says the judge did not read, by pseudonym.
  readonly leftOut = new Map<string, Pick<Card, 'left_out' | 'left_out_categories'>>()

  async readCard(id: string, pseudonym: string, applicantsOnly = false): Promise<Card> {
    this.check()
    this.cardReads.push(applicantsOnly)
    await this.readPosting(id)
    const found = this.ranking.find((c) => c.pseudonym === pseudonym)
    if (found === undefined) throw new ApiError(404, 'no CV with this pseudonym')
    const count = (status: string) => found.judgements.filter((j) => j.status === status).length
    return {
      posting_id: id,
      title: 'Backend Engineer',
      pseudonym,
      rank: found.rank,
      pool_size: this.ranking.length,
      score: found.score,
      coverage: found.coverage,
      similarity: found.similarity,
      counts: {
        met: count('met'),
        partial: count('partial'),
        not_met: count('not_met'),
        unknown: count('unknown'),
      },
      items: found.judgements,
      dates_apart: found.dates_apart ?? false,
      pending_cv: this.pending.has(pseudonym),
      duplicate_of: found.duplicate_of ?? '',
      ...this.leftOut.get(pseudonym),
      reserve: found.reserve ?? null,
    }
  }

  async askQuestion(_id: string, pseudonym: string, question: string): Promise<Answer> {
    this.check()
    this.questions.push(question)
    if (this.askHold) await this.askHold
    if (this.askFails) throw new ApiError(503, 'the model server did not answer')
    return { pseudonym, question, ...this.answer }
  }

  private guard() {
    this.check()
    if (this.unauthorized) throw new ApiError(401, 'the approval endpoints need the API token')
  }

  record: EvaluationRecord = { judge: 'model@digest#v1', checks: [], requests: [] }

  async readRecord(): Promise<EvaluationRecord> {
    this.guard()
    return this.record
  }

  async listApprovals(): Promise<Approval[]> {
    this.guard()
    return this.approvals
  }

  // How many pages of the approval list were asked for.
  pageCalls = 0

  async pageApprovals(query: ApprovalPageQuery): Promise<ApprovalPage> {
    this.guard()
    this.pageCalls += 1
    return pageOf(this.approvals, query)
  }

  async requestApproval(input: ApprovalInput): Promise<Approval> {
    this.guard()
    // As the server does: a typed place wins, else an online address.
    const location = input.location || (input.online ? this.address() : '')
    const made: Approval = {
      id: this.approvals.length + 1,
      pseudonym: input.pseudonym,
      action: 'invitation',
      requested_by: input.requested_by ?? 'interface',
      reason: input.reason,
      status: 'pending',
      decided_by: null,
      note: null,
      starts_at: input.starts_at,
      minutes: input.minutes,
      // As the server does: a typed place wins, else an online address.
      location,
      language: input.language,
      own_server: this.isOwn(location),
      sent: false,
      parent_id: null,
      requested_at: new Date(2026, 10, 12, 14, 2).toISOString(),
      decided_at: null,
      completed_at: null,
    }
    this.approvals.push(made)
    if (input.posting_id) this.invitedFor.set(made.id, input.posting_id)
    return made
  }

  // The posting each invitation named, and the job titles of the postings,
  // as the server keeps them.
  invitedFor = new Map<number, string>()
  postingTitles: Record<string, string> = {}

  // The names the identity store would give, by pseudonym, and who each
  // answer was shown to (the server writes that down).
  candidateNames: Record<string, string> = {}
  shownTo: string[] = []
  async listInterviewNames(shownTo: string): Promise<ShownName[]> {
    this.guard()
    if (!shownTo) throw new ApiError(422, 'shown_to is not a role')
    this.shownTo.push(shownTo)
    return (await this.listInterviews())
      .filter((i) => i.state === 'scheduled' && this.candidateNames[i.pseudonym])
      .map((i) => ({ interview_id: i.id, pseudonym: i.pseudonym, name: this.candidateNames[i.pseudonym] }))
  }

  // The working day the fake server has (a test can replace it).
  schedule: Schedule = {
    work_start: '09:00',
    work_end: '18:00',
    lunch_start: '12:00',
    lunch_end: '13:00',
    timezone: '',
    work_days: [1, 2, 3, 4, 5],
    special_days: [],
    min_notice_days: 3,
    country: 'TR',
    online_meetings: true,
    offset: offsetText(-new Date().getTimezoneOffset()),
    offset_minutes: -new Date().getTimezoneOffset(),
  }

  // What the fake server suggests when asked (a test can replace it).
  suggestion: string | null = null
  suggests: SuggestInput[] = []

  async suggestSlot(input: SuggestInput): Promise<{ starts_at: string | null }> {
    this.guard()
    this.suggests.push(input)
    return { starts_at: this.suggestion }
  }

  async readSchedule(): Promise<Schedule> {
    return this.schedule
  }

  async saveSchedule(input: ScheduleInput): Promise<Schedule> {
    this.guard()
    if (input.work_days.length === 0) throw new ApiError(422, 'at least one working day is needed')
    if (input.work_end <= input.work_start) throw new ApiError(422, 'the working day must end after it starts')
    if (input.timezone && !input.timezone.includes('/') && input.timezone !== 'UTC')
      throw new ApiError(422, 'the time zone is not known')
    this.schedule = { ...this.schedule, ...input }
    return this.schedule
  }

  async putSpecialDay(input: SpecialDay): Promise<Schedule> {
    this.guard()
    if (input.kind === 'short' && !input.ends_at) throw new ApiError(422, 'a short day needs an end time')
    if (this.schedule.special_days.some((d) => d.day === input.day && d.official))
      throw new ApiError(422, 'an official holiday cannot be changed')
    const rest = this.schedule.special_days.filter((d) => d.day !== input.day)
    this.schedule = { ...this.schedule, special_days: [...rest, { ...input, official: false }].sort((a, b) => (a.day < b.day ? -1 : 1)) }
    return this.schedule
  }

  async deleteSpecialDay(day: string): Promise<Schedule> {
    this.guard()
    const found = this.schedule.special_days.find((d) => d.day === day)
    if (!found) throw new ApiError(404, 'no special day on this date')
    if (found.official) throw new ApiError(422, 'an official holiday cannot be changed')
    this.schedule = { ...this.schedule, special_days: this.schedule.special_days.filter((d) => d.day !== day) }
    return this.schedule
  }

  // A sent invitation as the API shows it: moved by its carried-out
  // reschedules, closed by a carried-out cancel, with a change that waits.
  async listInterviews(): Promise<Interview[]> {
    this.guard()
    const found = this.approvals
      .filter((a) => a.action === 'invitation' && a.sent)
      .map((first) => {
        let current = first
        let state: Interview['state'] = 'scheduled'
        let changes = 0
        let open: Approval | null = null
        for (const each of this.approvals.filter((a) => a.parent_id === first.id)) {
          if (each.status === 'rejected') continue
          if (!each.sent) {
            open = each
            continue
          }
          changes += 1
          if (each.action === 'cancel') state = 'cancelled'
          else current = each
        }
        return {
          id: first.id,
          pseudonym: first.pseudonym,
          reason: first.reason,
          language: first.language,
          starts_at: current.starts_at,
          minutes: current.minutes,
          location: current.location,
          own_server: this.isOwn(current.location),
          room_closes_at: this.isOwn(current.location)
            ? (this.roomClosesAt ??
              new Date(Date.parse(current.starts_at) + (current.minutes + 30) * 60_000).toISOString())
            : null,
          state,
          changes,
          sent_at: first.completed_at ?? '',
          open_change: open,
          posting_id: this.invitedFor.get(first.id) ?? null,
          posting_title: this.postingTitles[this.invitedFor.get(first.id) ?? ''] ?? null,
        }
      })
    return found.sort((a, b) => (a.starts_at < b.starts_at ? -1 : 1))
  }

  // A new address each time, like the server's. With `server` set, the rooms
  // are on our own meeting server (an address that opens nothing without a
  // token), as in the signed mode of the real server.
  server: string | null = null
  private rooms = 0
  address(): string {
    this.rooms += 1
    return `${this.server ?? 'https://meet.jit.si'}/room-${this.rooms}-abcdefghijklmnop`
  }
  isOwn(location: string): boolean {
    return this.server !== null && location.startsWith(`${this.server}/`)
  }

  // The host's link: the room of the interview and a token, open from a
  // quarter of an hour before the start (`hostOpensAt` replaces that).
  hostLinkCalls: number[] = []
  hostOpensAt: string | null = null
  // When the rooms close; by default half an hour after the meeting ends,
  // as on the server (a time in the past shows a meeting that is over).
  roomClosesAt: string | null = null
  async hostLink(id: number): Promise<HostLink> {
    this.guard()
    this.hostLinkCalls.push(id)
    const interview = (await this.listInterviews()).find((i) => i.id === id)
    if (interview === undefined) throw new ApiError(404, `no interview ${id}`)
    if (interview.state === 'cancelled') throw new ApiError(409, `interview ${id} is cancelled`)
    const start = Date.parse(interview.starts_at)
    return {
      url: `${interview.location}?jwt=fake-host-token`,
      opens_at: this.hostOpensAt ?? new Date(start - 15 * 60_000).toISOString(),
      closes_at: new Date(start + (interview.minutes + 30) * 60_000).toISOString(),
    }
  }

  private async change(
    id: number,
    action: 'reschedule' | 'cancel',
    input?: RescheduleInput,
    asker?: string,
  ) {
    this.guard()
    const interview = (await this.listInterviews()).find((i) => i.id === id)
    if (interview === undefined) throw new ApiError(404, `no interview ${id}`)
    if (interview.state === 'cancelled') throw new ApiError(409, `interview ${id} is cancelled`)
    if (interview.open_change !== null) {
      throw new ApiError(409, `interview ${id} already has a change waiting`)
    }
    const location =
      action === 'cancel'
        ? interview.location
        : input
          ? input.location || (input.online ? this.address() : '')
          : interview.location
    const made: Approval = {
      id: this.approvals.length + 1,
      pseudonym: interview.pseudonym,
      action,
      requested_by: input?.requested_by ?? asker ?? 'interface',
      reason: interview.reason,
      status: 'pending',
      decided_by: null,
      note: null,
      starts_at: input?.starts_at ?? interview.starts_at,
      minutes: input?.minutes ?? interview.minutes,
      location,
      language: interview.language,
      own_server: this.isOwn(location),
      sent: false,
      parent_id: id,
      requested_at: new Date(2026, 10, 12, 14, 3).toISOString(),
      decided_at: null,
      completed_at: null,
    }
    this.approvals.push(made)
    return made
  }

  // When set, the next change is refused with this sentence (422), as the
  // server does for a time outside the hours.
  refuse: string | null = null

  async requestReschedule(id: number, input: RescheduleInput): Promise<Approval> {
    if (this.refuse) throw new ApiError(422, this.refuse)
    return this.change(id, 'reschedule', input)
  }

  // Like the server: the waiting invitation is closed with a note and a new
  // one waits in its place.
  async reviseRequest(id: number, input: RescheduleInput): Promise<Approval> {
    this.guard()
    if (this.refuse) throw new ApiError(422, this.refuse)
    const old = this.find(id)
    if (old.status !== 'pending' || old.action !== 'invitation') throw new ApiError(409, `request ${id} is ${old.status}`)
    const made = await this.requestApproval({
      pseudonym: old.pseudonym,
      reason: old.reason,
      starts_at: input.starts_at,
      minutes: input.minutes,
      location: input.location,
      online: input.online,
      language: old.language,
      requested_by: input.requested_by,
    })
    old.status = 'rejected'
    old.decided_by = input.requested_by ?? 'recruiter'
    old.note = `edited: see request ${made.id}`
    old.replaced_by = made.id
    return made
  }

  async requestCancel(id: number, requestedBy?: string): Promise<Approval> {
    return this.change(id, 'cancel', undefined, requestedBy)
  }

  private find(id: number): Approval {
    const found = this.approvals.find((a) => a.id === id)
    if (found === undefined) throw new ApiError(404, `no request ${id}`)
    return found
  }

  async readPreview(id: number): Promise<Preview> {
    this.guard()
    const found = this.find(id)
    return {
      subject: found.language === 'tr' ? 'ilk görüşme daveti' : 'Invitation to a first interview',
      body: `Hello [candidate name],\n\nWe would like to invite you.\n\nWhere: ${found.location}`,
      attachment: 'invitation.ics',
    }
  }

  // Each reserve put: pseudonym, person, note.
  readonly reserves: [string, string, string][] = []
  reserveFails = false

  async putReserve(_id: string, pseudonym: string, reservedBy: string, note: string) {
    this.guard()
    if (this.reserveFails) throw new ApiError(422, 'note looks like it holds identity (email)')
    this.reserves.push([pseudonym, reservedBy, note])
    const kept = { reserved_by: reservedBy, reserved_at: new Date(2026, 11, 3, 14, 20).toISOString(), note }
    const found = this.ranking.find((c) => c.pseudonym === pseudonym)
    if (found) found.reserve = kept
    return kept
  }

  async removeReserve(_id: string, pseudonym: string) {
    this.guard()
    const found = this.ranking.find((c) => c.pseudonym === pseudonym)
    const removed = Boolean(found?.reserve)
    if (found) found.reserve = null
    return { pseudonym, removed }
  }

  readonly yearChecks: [string, string, string, string][] = []

  async checkYears(
    _id: string,
    pseudonym: string,
    input: { skill: string; choice: 'met' | 'partial'; decided_by: string },
  ): Promise<{ skill: string; choice: string }> {
    this.guard()
    this.yearChecks.push([pseudonym, input.skill, input.choice, input.decided_by])
    const found = this.ranking.find((c) => c.pseudonym === pseudonym)
    const said = input.choice === 'met' ? 'a person confirmed the years' : 'a person counted the years as partly met'
    found?.judgements.forEach((j) => {
      if (j.skill === input.skill) {
        j.status = input.choice
        j.note = `${j.note}; ${said}`
      }
    })
    return { skill: input.skill, choice: input.choice }
  }

  async decide(id: number, approve: boolean, approver: string): Promise<Approval> {
    this.guard()
    this.decisions.push([id, approve, approver])
    const found = this.find(id)
    // As the server does: the one who asked does not decide.
    if (found.requested_by.toLowerCase() === approver.toLowerCase())
      throw new ApiError(409, 'a request cannot be decided by whoever asked')
    found.status = approve ? 'approved' : 'rejected'
    found.decided_by = approver
    found.decided_at = new Date(2026, 10, 12, 14, 5).toISOString()
    return found
  }

  async sendInvitation(id: number): Promise<Approval> {
    this.guard()
    this.sends.push(id)
    if (this.sendFails) throw new ApiError(502, 'the e-mail could not be sent: down')
    const found = this.find(id)
    found.sent = true
    found.completed_at = new Date(2026, 10, 12, 14, 6).toISOString()
    return found
  }

  async readAudit(): Promise<AuditSummary> {
    this.guard()
    const sent = this.approvals.filter((a) => a.sent).length
    return {
      requests: this.approvals.length,
      carried_out: sent,
      openings: sent,
      violations: 0,
      warnings: 0,
      unapproved: 0,
    }
  }

  async readHealth(): Promise<Health> {
    this.check()
    return this.health
  }

  // The model downloads: each start moves a role to pulling, and a test
  // sets the next state it reads.
  pulls: Pulls = {
    model: { name: 'qwen3:8b', state: 'idle', completed: 0, total: 0 },
    ocr: { name: 'deepseek-ocr', state: 'idle', completed: 0, total: 0 },
    embedding: { name: 'intfloat/multilingual-e5-small', state: 'idle', completed: 0, total: 0 },
  }
  pullsStarted: PullRole[] = []

  async readPulls(): Promise<Pulls> {
    this.check()
    return structuredClone(this.pulls)
  }

  async startPull(role: PullRole): Promise<Pull> {
    this.guard()
    this.pullsStarted.push(role)
    this.pulls[role] = { ...this.pulls[role], state: 'pulling', completed: 0, total: 0 }
    return { ...this.pulls[role] }
  }

  // The extraction measures: a test sets what the next read gives; a start
  // moves the run to running unless `measureRefusal` names a reason.
  measures: Measures = {
    run: { state: 'idle', set: '', progress: null },
    sets: [],
    checks: [],
    noise: 0.02,
    model_ready: true,
  }
  measuresStarted: MeasureName[] = []
  measureRefusal: string | null = null

  // What the next read of the reading counts gives.
  signals: ReadingSignals = { postings: 0, readers: [], skipped: {} }

  async readSignals(): Promise<ReadingSignals> {
    return structuredClone(this.signals)
  }

  async readMeasures(): Promise<Measures> {
    this.check()
    return structuredClone(this.measures)
  }

  async startMeasure(name: MeasureName): Promise<MeasureRunState> {
    this.guard()
    if (this.measureRefusal !== null) throw new ApiError(409, this.measureRefusal)
    this.measuresStarted.push(name)
    this.measures.run = { state: 'running', set: name, progress: null }
    return { ...this.measures.run }
  }

  measureStops = 0

  async stopMeasure(): Promise<MeasureRunState> {
    this.guard()
    this.measureStops += 1
    this.measures.run = { state: 'stopped', set: this.measures.run.set, progress: null }
    return { ...this.measures.run }
  }

  // What the "separation" says of a CV sent with no typed identity, what
  // was typed with each file, and the confirmations asked for.
  nextIdentity: IdentityStatus = 'guessed'
  // The next file is read only in part.
  nextPartly = false
  private readonly partly = new Set<string>()
  // The next file holds a range of dates apart from every job.
  nextApart = false
  private readonly apart = new Set<string>()
  // Newer CVs that wait for a person, by pseudonym, and the decisions made.
  readonly pending = new Map<string, string>()
  readonly pendingDecisions: [string, boolean][] = []
  readonly sentIdentities: (IdentityInput | undefined)[] = []
  readonly confirmations: { pseudonym: string; identity: IdentityInput }[] = []
  readonly statuses = new Map<string, IdentityStatus>()

  async confirmIdentity(pseudonym: string, identity: IdentityInput) {
    this.check()
    this.confirmations.push({ pseudonym, identity })
    this.statuses.set(pseudonym, 'confirmed')
    return { pseudonym, identity: 'confirmed' as const }
  }

  async listCvs(): Promise<CvSummary[]> {
    this.check()
    return [...this.cvs].map(([pseudonym, content]) => ({
      identity: this.statuses.get(pseudonym),
      partly_read: this.partly.has(pseudonym),
      dates_apart: this.apart.has(pseudonym),
      pending_cv: this.pending.has(pseudonym),
      pseudonym,
      characters: content.length,
      origins: this.origins.get(pseudonym) ?? [
        { source: 'recruiter', posting_id: '', added_at: '2026-11-24T10:00:00+00:00', consent: '' },
      ],
    }))
  }

  async readPendingCv(pseudonym: string): Promise<PendingCv> {
    this.guard()
    const newer = this.pending.get(pseudonym)
    if (newer === undefined) throw new ApiError(404, 'no newer CV waits for this pseudonym')
    return {
      pseudonym,
      content: this.cvs.get(pseudonym) ?? '',
      newer,
      posting_id: 'P-2',
      received_at: '2026-12-02T18:00:00+00:00',
    }
  }

  async decidePendingCv(pseudonym: string, take: boolean) {
    this.guard()
    const newer = this.pending.get(pseudonym)
    if (newer === undefined) throw new ApiError(404, 'no newer CV waits for this pseudonym')
    this.pendingDecisions.push([pseudonym, take])
    if (take) this.cvs.set(pseudonym, newer)
    this.pending.delete(pseudonym)
    return { pseudonym, taken: take }
  }

  // The erasures made, as (pseudonym, erased by); only the recruiter's role
  // is taken, as the server does.
  readonly erasures: [string, string][] = []

  async eraseCv(pseudonym: string, erasedBy: string): Promise<Erasure> {
    this.guard()
    if (erasedBy !== 'recruiter') throw new ApiError(403, 'erased_by: this step is for the other role')
    if (!this.cvs.has(pseudonym)) throw new ApiError(404, 'no candidate with this pseudonym')
    this.cvs.delete(pseudonym)
    this.statuses.delete(pseudonym)
    this.erasures.push([pseudonym, erasedBy])
    return { pseudonym, cv_removed: true, identity_removed: true, requests_closed: 0 }
  }

  async readSameCvs(pseudonym: string): Promise<SameCvs> {
    this.check()
    return { pseudonym, same_as: this.sameCvs.get(pseudonym) ?? [] }
  }

  async readCv(pseudonym: string): Promise<CvContent> {
    this.check()
    const content = this.cvs.get(pseudonym)
    if (content === undefined) throw new ApiError(404, 'no CV with this pseudonym')
    return { pseudonym, content }
  }

  // The files sent as files (PDF, PNG, JPEG), by name; `fileError` makes the
  // next one fail as the API would.
  readonly fileUploads: string[] = []
  fileError: ApiError | null = null

  async uploadCvFile(file: File, identity?: IdentityInput): Promise<CvCreated> {
    this.check()
    this.fileUploads.push(file.name)
    this.sentIdentities.push(identity)
    if (this.fileError !== null) throw this.fileError
    // The stand-in for the reading model: a file that holds text is "read"
    // as that text, a PDF or a picture as a fixed line.
    const held = await file.text()
    const read = /^(%PDF|\x89PNG)/.test(held) || held === 'x' ? '' : held
    const created = await this.uploadCv(
      read || `Reader of ${file.name}\nPython developer, 4 years.`,
    )
    const status = identity?.name ? 'confirmed' : this.nextIdentity
    this.statuses.set(created.pseudonym, status)
    if (this.nextPartly) this.partly.add(created.pseudonym)
    if (this.nextApart) this.apart.add(created.pseudonym)
    return {
      ...created,
      identity: status,
      pages: 1,
      partly_read: this.nextPartly,
      dates_apart: this.nextApart,
    }
  }

  async uploadCv(text: string): Promise<CvCreated> {
    this.check()
    this.uploads.push(text)
    if (this.failFrom !== null && this.uploads.length >= this.failFrom) {
      throw new ApiError(413, 'the text is too long')
    }
    const content = text
      .replace(/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g, '[EMAIL]')
      .replace(/\+\d[\d ]{8,}/g, '[PHONE]')
      .replace(/^[^\n]*\n/, '[NAME]\n')
    // The same person is the one with the same first line (the name).
    const person = text.split('\n')[0]
    const known = this.people.get(person)
    if (known !== undefined) {
      const same = this.cvs.get(known) === content
      this.cvs.set(known, content)
      return { pseudonym: known, status: same ? 'unchanged' : 'updated' }
    }
    const pseudonym = `C-${String(1000 + this.cvs.size)}`
    this.people.set(person, pseudonym)
    this.cvs.set(pseudonym, content)
    return { pseudonym, status: 'added' }
  }
}
