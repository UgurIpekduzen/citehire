"""Request and response shapes of the API.

None of the responses holds a name or a contact detail: a candidate is a
pseudonym and what the system found in the CV text without identity.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

# A posting or a CV longer than this is refused at the door; the model
# stage refuses anything that would not fit its context window as well.
MAX_TEXT_CHARS = 20_000


class TextIn(BaseModel):
    """A posting or a CV as plain text."""

    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)


class CloudReadingOut(BaseModel):
    """The setting of the cloud reading of postings; never the key."""

    enabled: bool
    has_key: bool
    model: str
    paused: bool


class CloudReadingIn(BaseModel):
    """A change of the setting: what is left out stays as it is."""

    enabled: bool | None = None
    key: str | None = Field(default=None, min_length=20, max_length=400)


class TaggerOut(BaseModel):
    """The install and the server of the optional name tagger."""

    install: str  # missing, installing, installed or failed
    step: str | None
    steps: list[str]
    failure: str | None  # uv, disk or the step that failed
    enabled: bool
    fixed: bool  # the installation keeps it on
    server: str  # off, starting, running or stopped


class TaggerIn(BaseModel):
    """Whether the name tagger is to be on."""

    enabled: bool


class RequirementOut(BaseModel):
    """A requirement taken from a posting, with its quote."""

    skill: str
    importance: str
    min_years: int | None
    quote: str
    # Requirements of one group are alternatives: one of them is enough.
    group: str | None = None


class ExcludedOut(BaseModel):
    """A requirement left out because it touches a protected attribute."""

    skill: str
    categories: list[str]
    quote: str


class DroppedOut(BaseModel):
    """An item the checks removed from the extraction, with the reason."""

    skill: str
    reason: str


class WeightsOut(BaseModel):
    """How much a requirement counts in the score, by importance."""

    required: float
    preferred: float
    # The share of the score that comes from the similarity of the CV to
    # the posting; 0 means it is shown but does not count.
    similarity: float = 0.0


class PostingOut(BaseModel):
    """What the system understood of a posting."""

    posting_id: str
    title: str | None
    # The posting as it was uploaded, so the interface can show it again.
    text: str = ""
    requirements: list[RequirementOut]
    excluded: list[ExcludedOut]
    dropped: list[DroppedOut]
    # True once a person confirmed or corrected the requirements.
    approved: bool = False
    weights: WeightsOut = WeightsOut(required=2.0, preferred=1.0)
    # Who read the posting just uploaded ("local" or "cloud"), and why the
    # cloud was on and not used; a posting read again later says "local".
    read_by: str = "local"
    cloud_skipped: str | None = None


class RequirementIn(BaseModel):
    """A requirement as a person confirms or corrects it."""

    skill: str = Field(min_length=1, max_length=200)
    importance: Literal["required", "preferred"]
    min_years: int | None = Field(default=None, ge=0, le=60)
    # The words of the posting that state it. A requirement a person adds
    # has none and is its own quote.
    quote: str | None = Field(default=None, max_length=1000)
    # Kept as extracted; a person ungroups by sending none.
    group: str | None = Field(default=None, max_length=20)


class RequirementsIn(BaseModel):
    """The list a person confirms; it replaces the extracted requirements."""

    # A cloud model read 81 items from one long posting (2026-12-08), and a
    # list over the limit cannot be approved. Each item is one more question
    # about each CV, so a ranking takes longer as the list grows.
    requirements: list[RequirementIn] = Field(min_length=1, max_length=100)


class CvOut(BaseModel):
    """The answer to a CV upload: its pseudonym and nothing of its identity.

    `status` says what happened to the pool: "added" (a new person),
    "unchanged" (the same person with the same CV was already there),
    "updated" (the same person, a changed CV: the new text replaces it) or
    "kept" (an application of a person already there with another text:
    the CV kept stays, as an application proves no more than a name and an
    address, and the new text waits for a person, `pending_cv`).
    """

    pseudonym: str
    status: Literal["added", "unchanged", "updated", "kept"] = "added"
    # True when the OCR model left a part of the file unread (see
    # `CvSummary.partly_read`).
    partly_read: bool = False
    # True when a range of dates stands apart from every job (see
    # `CvSummary.dates_apart`).
    dates_apart: bool = False
    # How far the separation can be trusted (see `CvSummary.identity`).
    identity: Literal["confirmed", "guessed", "uncertain"] = "guessed"
    # For a CV that came as a file: the pages the OCR model read. 0 for a
    # CV added as text (tests and the demo only).
    pages: int = 0
    # For an application: the code to withdraw, given once, when the note
    # is made. Left out of the reply (None) for a recruiter's CV and when
    # the person had already applied to the posting. It erases the person
    # only when this application brought them in; else it takes back this
    # application.
    withdraw_code: str | None = None


class WithdrawIn(BaseModel):
    """A candidate's request to be erased: the code from the application."""

    code: str = Field(min_length=1, max_length=40)


class WithdrawOut(BaseModel):
    """The answer to a withdrawal: that it was done, and nothing more."""

    withdrawn: bool


class JudgementOut(BaseModel):
    """How a CV meets one requirement, with the quote that shows it."""

    skill: str
    importance: str
    # Judgements of one group are of alternatives: one of them is enough.
    group: str | None = None
    status: str
    quote: str
    note: str
    # On the card only: a met whose quote stands in a list of skills alone
    # (`requirement_match.list_only`). The judgement keeps its status; the
    # card asks a person to look for a job that used it.
    list_only: bool = False


class YearsCheckIn(BaseModel):
    """A person's answer about a requirement of years that waits for one."""

    skill: str = Field(min_length=1, max_length=200)
    # "met" confirms the judgement, "partial" lowers it.
    choice: Literal["met", "partial"]
    decided_by: str = Field(min_length=1, max_length=100)


class YearsCheckOut(BaseModel):
    """The answer as it was kept."""

    skill: str
    choice: str


class RecordAnswerOut(BaseModel):
    """One answer a person gave about a requirement of years."""

    skill: str
    choice: str
    decided_by: str
    decided_at: str


class RecordRequestOut(BaseModel):
    """A request for approval as an evaluation record shows it.

    The place, the reason and the note are left out: they are free text a
    person typed, and a record is made to be handed on.
    """

    id: int
    action: str
    status: str
    requested_by: str
    requested_at: str
    decided_by: str | None
    decided_at: str | None
    completed_at: str | None
    starts_at: str
    parent_id: int | None = None


class RecordOut(BaseModel):
    """What a candidate's card does not say about how it was decided."""

    # The model, its pinned digest and the version of the judging rules.
    judge: str
    checks: list[RecordAnswerOut]
    requests: list[RecordRequestOut]


class ReserveIn(BaseModel):
    """A person sets a candidate aside for a posting."""

    reserved_by: str = Field(min_length=1, max_length=100)
    # Why, in a few words; optional. Scanned for identity like a note of
    # an approval.
    note: str = Field(default="", max_length=300)


class ReserveOut(BaseModel):
    """Who set a candidate aside for a posting, when, and why."""

    reserved_by: str
    reserved_at: str
    note: str


class ReserveRemovedOut(BaseModel):
    """Whether a candidate was taken out of a posting's reserves."""

    pseudonym: str
    removed: bool


class CandidateOut(BaseModel):
    """A ranked candidate and the reasons behind the score."""

    # The place among people: a CV that repeats another has the place of
    # the one it repeats (`ranking.people_places`), as on the card.
    rank: int
    pseudonym: str
    score: float
    coverage: float
    similarity: float
    # The pseudonym of the candidate whose CV this one repeats, or "".
    duplicate_of: str = ""
    # True when this person applied to the posting (a recruiter-added CV is
    # ranked too, and is False).
    applied: bool = False
    # True when the CV was read only in part (see `CvSummary.partly_read`).
    partly_read: bool = False
    # True when a range of dates stands apart from every job (see
    # `CvSummary.dates_apart`).
    dates_apart: bool = False
    # Set when a person put the candidate on this posting's reserves; the
    # rank and score do not change.
    reserve: ReserveOut | None = None
    judgements: list[JudgementOut]


class ErasureOut(BaseModel):
    """What the erasure of a candidate removed."""

    pseudonym: str
    cv_removed: bool
    identity_removed: bool
    requests_closed: int


class RankingOut(BaseModel):
    """The ranked list for a posting, best candidate first."""

    posting_id: str
    # How many people in the pool applied to this posting, whether or not
    # the list is cut to them.
    applicants: int = 0
    candidates: list[CandidateOut]


class BestSoFar(BaseModel):
    """One of the best candidates among the CVs judged so far."""

    pseudonym: str
    score: float
    met: int
    total: int


class ProgressOut(BaseModel):
    """How far the judging of the pool for a posting has come.

    `best` ranks only the CVs judged so far, so it is provisional: a CV
    not yet judged may still take a place in it.
    """

    posting_id: str
    done: int
    total: int
    best: list[BestSoFar] = []


class PostingSummary(BaseModel):
    """One posting in the list of postings."""

    posting_id: str
    title: str | None
    requirements: int
    approved: bool = False


class OriginOut(BaseModel):
    """One way a CV came into the pool: by a recruiter or by an application.

    `posting_id` is the posting the person applied to, or "" for a CV a
    recruiter added.
    """

    source: Literal["recruiter", "application"]
    posting_id: str = ""
    added_at: str
    # The version of the consent text an applicant agreed to.
    consent: str = ""


IdentityStatus = Literal["confirmed", "guessed", "uncertain"]


class IdentityIn(BaseModel):
    """The identity of a candidate, typed by a person who has the CV."""

    name: str = Field(min_length=1, max_length=120)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=40)


class IdentityOut(BaseModel):
    """That a typed identity was taken: no value comes back."""

    pseudonym: str
    identity: IdentityStatus


class CvSummary(BaseModel):
    """One CV in the pool: its pseudonym, its length and where it came from."""

    pseudonym: str
    characters: int
    origins: list[OriginOut] = []
    # "uncertain": kept out of ranking and questions until someone types the
    # candidate's identity (`POST /cvs/{pseudonym}/identity`).
    identity: Literal["confirmed", "guessed", "uncertain"] = "guessed"
    # True when the top of the first page held lines the OCR text lacks:
    # the CV is ranked, on less than the file holds.
    partly_read: bool = False
    # True when the reading still holds a range of dates apart from every
    # job: a job's years may be unknown, so a person should look at them.
    dates_apart: bool = False
    # True when an application brought a newer CV that waits for a person
    # (`GET /cvs/{pseudonym}/pending`).
    pending_cv: bool = False


class SameCvsOut(BaseModel):
    """The CVs of the pool whose text nearly matches one CV."""

    pseudonym: str
    # Pseudonyms only: the CVs that repeat this one or that it repeats.
    same_as: list[str] = []


class PendingCvOut(BaseModel):
    """A newer CV next to the kept one, both identity-free."""

    pseudonym: str
    # The CV ranked now.
    content: str
    # The newer text an application brought; nothing reads it yet.
    newer: str
    posting_id: str
    received_at: str


class PendingDecisionIn(BaseModel):
    """Whether the newer CV takes the place of the kept one."""

    take: bool


class PendingDecisionOut(BaseModel):
    """What was done with the newer CV."""

    pseudonym: str
    taken: bool


class CvContentOut(BaseModel):
    """The identity-free content of one CV."""

    pseudonym: str
    content: str


class CardCountsOut(BaseModel):
    """How many requirements of a card have each status.

    A group of alternatives counts once, with its best status.
    """

    met: int
    partial: int
    not_met: int
    unknown: int


class CardOut(BaseModel):
    """The card of one candidate: score, rank and the quotes behind it."""

    posting_id: str
    title: str | None
    pseudonym: str
    rank: int
    pool_size: int
    score: float
    coverage: float
    similarity: float
    counts: CardCountsOut
    items: list[JudgementOut]
    # True when the reading holds a range of dates apart from every job
    # (`CvSummary.dates_apart`): a requirement of years may be unknown for
    # that reason, so the card asks a person to read the years in the CV.
    dates_apart: bool = False
    # True when a newer CV of this person waits for a person to decide: the
    # card is still the kept CV's.
    pending_cv: bool = False
    # The pseudonym of the CV this one repeats (`CandidateOut.duplicate_of`),
    # so the card says what the shortlist knows; empty when it repeats none.
    duplicate_of: str = ""
    # The stretches of the CV text (start and end, in characters) that
    # state a protected category and so were left out of what the model
    # judged (`left_out.spans`), and those categories. The text is the one
    # `GET /cvs/{pseudonym}` gives, so the card can mark them.
    left_out: list[tuple[int, int]] = []
    left_out_categories: list[str] = []
    # Set when the candidate is on this posting's reserves
    # (`CandidateOut.reserve`).
    reserve: ReserveOut | None = None


class QuestionIn(BaseModel):
    """A question about one candidate."""

    question: str = Field(min_length=1, max_length=300)


class AnswerOut(BaseModel):
    """The answer to a question: yes, no, unknown or refuse, with a quote."""

    pseudonym: str
    question: str
    answer: str
    evidence: str
    reason: str | None


class AgentRunOut(BaseModel):
    """What an agent run on a ranking task came to."""

    posting_id: str
    # The order the agent gave, and the order the program computes in code
    # for the same pool: the agent copies the order of a tool, so a changed
    # tool answer shows up as a difference between the two.
    order: list[str]
    code_order: list[str]
    agrees: bool
    strict: bool
    tools: list[str]
    steps: int
    seconds: float
    failure: str | None
    intent: str | None
    verdict: str | None


class ApprovalIn(BaseModel):
    """A request to invite one candidate."""

    pseudonym: str = Field(min_length=1, max_length=40)
    reason: str = Field(min_length=1, max_length=100)
    starts_at: datetime
    minutes: int = 45
    location: str = Field(default="", max_length=200)
    # With no place typed, the invitation gets a new online meeting address;
    # left out, it gets one when our own meeting server is set.
    online: bool | None = None
    language: str = "en"
    requested_by: str = Field(default="recruiter", max_length=100)
    # The posting the candidate is invited for; the interviews screen names
    # its title. Left out, the interview names no position.
    posting_id: str | None = Field(default=None, max_length=64)


class ChangeIn(BaseModel):
    """A request to move a sent invitation to a new time, length or place."""

    starts_at: datetime
    minutes: int = 45
    location: str = Field(default="", max_length=200)
    # With no place typed, the move gets a new online meeting address; left
    # out, it gets one when our own meeting server is set.
    online: bool | None = None
    requested_by: str = Field(default="recruiter", max_length=100)


class CancelIn(BaseModel):
    """A request to cancel a sent invitation."""

    requested_by: str = Field(default="recruiter", max_length=100)


class DecisionIn(BaseModel):
    """A person's decision on a request."""

    approve: bool
    approver: str = Field(min_length=1, max_length=100)
    note: str = Field(default="", max_length=400)


class ApprovalOut(BaseModel):
    """A request for approval and what became of it."""

    # For an invitation closed because it was edited: the request that
    # took its place.
    replaced_by: int | None = None
    id: int
    pseudonym: str
    action: str
    requested_by: str
    reason: str
    status: str
    decided_by: str | None
    note: str | None
    starts_at: str
    minutes: int
    location: str
    language: str
    # True when the place is a room on our own meeting server: its address
    # opens nothing without a token (the host's comes from host-link).
    own_server: bool = False
    sent: bool
    # For a reschedule or a cancel: the number of the interview it changes.
    parent_id: int | None = None
    # When it was asked, decided and carried out (UTC, ISO 8601).
    requested_at: str
    decided_at: str | None
    completed_at: str | None


class ApprovalCountsOut(BaseModel):
    """How many requests each group of the approval list holds."""

    pending: int
    approved: int
    sent: int
    rejected: int
    # Closed because a person edited them; a new request took their place.
    edited: int


class ApprovalPageOut(BaseModel):
    """One page of the approval list, with the counts of its filters."""

    # The filter the page was made for; the opening one when none was asked.
    state: str
    # The page in the list's order: groups pending, approved, sent,
    # rejected; a chain that stands together is never cut.
    items: list[ApprovalOut]
    # Every request of the interviews on the page (and of the one linked),
    # for the steps of a request and the "cancelled later" mark.
    related: list[ApprovalOut]
    # The request asked for by number when the page does not hold it.
    linked: ApprovalOut | None = None
    counts: ApprovalCountsOut
    # How many of each group the filter and the typed code give.
    groups: ApprovalCountsOut
    # Entries the filter and the typed code give in all.
    total: int
    # Requests of interviews cancelled more than `hidden_days` days ago.
    hidden: int
    hidden_days: int
    next_offset: int | None = None


CLOCK = r"^([01]\d|2[0-3]):[0-5]\d$"


class SpecialDayIn(BaseModel):
    """A holiday or a short day: a date, a name, a kind and an end."""

    day: date
    name: str = Field(max_length=200)
    kind: Literal["holiday", "short"]
    # Only for a short day: when it ends (HH:MM).
    ends_at: str | None = Field(default=None, pattern=CLOCK)


class SpecialDayOut(BaseModel):
    """A special day as the screens show it."""

    day: str
    name: str
    kind: str
    ends_at: str | None
    # An official day is locked: it cannot be changed or removed.
    official: bool
    # The English name of an official day; "" when there is none.
    name_en: str = ""


class ScheduleIn(BaseModel):
    """New working hours: wall-clock times written HH:MM."""

    work_start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    work_end: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    lunch_start: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    lunch_end: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    # A zone name such as Europe/Istanbul; "" is the clock of the machine
    # the API runs on; left out, the zone stays as it is.
    timezone: str | None = Field(default=None, max_length=64)
    # ISO weekdays, Monday 1 to Sunday 7; left out, they stay as they are.
    work_days: list[Annotated[int, Field(ge=1, le=7)]] | None = Field(
        default=None, max_length=7
    )
    # A country code such as TR whose official holidays count; left out,
    # the country stays as it is.
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")


class SuggestIn(BaseModel):
    """A wanted meeting time for which a free one is asked."""

    starts_at: datetime
    minutes: int = 45
    # The interview that is being moved: it may keep its own time.
    interview_id: int | None = None
    # Give nothing earlier than this many days from now (a new invitation
    # asks for the notice the settings give; 0 is no limit).
    min_days: int = Field(default=0, ge=0, le=60)


class SuggestOut(BaseModel):
    """The nearest free time, or none within two weeks."""

    starts_at: str | None


class ScheduleOut(BaseModel):
    """The hours an interview may be planned in."""

    # Wall-clock times as HH:MM, in the zone whose offset from UTC is
    # `offset` today (for example "UTC+03:00") and in minutes.
    work_start: str
    work_end: str
    lunch_start: str
    lunch_end: str
    # The zone's name, "" for the clock of the machine the API runs on.
    timezone: str
    # The working weekdays (Monday 1 to Sunday 7) and the special days.
    work_days: list[int]
    special_days: list[SpecialDayOut]
    # How many days ahead a new interview is suggested at the least.
    min_notice_days: int
    # The country whose official holidays are written (two letters).
    country: str = "TR"
    # Whether online meetings are on: our own meeting server is set.
    online_meetings: bool = False
    offset: str
    offset_minutes: int


class HostLinkOut(BaseModel):
    """The link the host opens an interview's room with (a credential)."""

    url: str
    # When the room opens and closes for a token (UTC, ISO 8601).
    opens_at: str
    closes_at: str


class InterviewOut(BaseModel):
    """A sent invitation as it stands after the changes made to it."""

    id: int
    pseudonym: str
    reason: str
    language: str
    # The meeting as it stands now (UTC, ISO 8601), its length and place.
    starts_at: str
    minutes: int
    location: str
    # True when the place is a room on our own meeting server.
    own_server: bool = False
    # When the room of our own server closes (UTC, ISO 8601): after it no
    # link of the interview opens the room. None for any other place.
    room_closes_at: str | None = None
    # "scheduled" or "cancelled".
    state: str
    # How many changes were carried out.
    changes: int
    sent_at: str
    # A change that waits for a decision or for sending, if there is one.
    open_change: ApprovalOut | None
    # The posting the candidate is invited for and its job title, when the
    # request named a posting that is still there and has a title.
    posting_id: str | None = None
    posting_title: str | None = None


class ShownNameOut(BaseModel):
    """The name of the candidate of a scheduled interview.

    Only the name, only for an invitation that was sent and not cancelled,
    and each answer is written down with the person it was shown to.
    """

    interview_id: int
    pseudonym: str
    name: str


class PreviewOut(BaseModel):
    """The invitation as it will read, the name left as a mark."""

    subject: str
    body: str
    attachment: str


class FindingOut(BaseModel):
    """One thing the audit of the records found, for the interface."""

    severity: Literal["violation", "warning"]
    # What the finding is about (`audit.RUN_NOT_APPROVED` and the others);
    # the interface writes its sentence from this, in its language.
    code: str
    request_id: int | None
    pseudonym: str | None
    # In English, as the audit writes it.
    detail: str


class AuditOut(BaseModel):
    """What the audit of the approval records found."""

    requests: int
    carried_out: int
    openings: int
    violations: int
    warnings: int
    # Openings or actions that no approval stands behind.
    unapproved: int
    # Refused steps on the record, and the erasures of candidates.
    refused: int = 0
    erasures: int = 0
    # Names shown on the screen of the interviews.
    showings: int = 0
    # Each finding, so a person reads them in the application; they hold
    # request numbers and pseudonyms, never an identity value.
    findings: list[FindingOut] = []


class ComponentOut(BaseModel):
    """One part of the system and what is known of it."""

    id: str
    kind: Literal["core", "optional"]
    status: Literal["ok", "down", "locked"]
    # How long the part took to answer, when it was asked over the network.
    seconds: float | None
    facts: dict[str, str | int | float | bool | None]


class CheckOut(BaseModel):
    """A start-up check: passed, failed, or not known yet (None)."""

    id: str
    ok: bool | None
    # In English, as the preflight prints it.
    detail: str
    # The values behind the detail, so the interface can write it in its
    # own language; empty when there are none.
    facts: dict[str, str | int | None] = {}


class ModeOut(BaseModel):
    """The mode the system runs in."""

    data: str
    cloud_paused: bool


class HealthOut(BaseModel):
    """The health of the system."""

    status: Literal["ok", "degraded", "down"]
    checked_at: str
    mode: ModeOut
    components: list[ComponentOut]
    startup: list[CheckOut]


class PullOut(BaseModel):
    """How far the download of one of the application's models got."""

    name: str
    state: Literal["idle", "queued", "pulling", "done", "failed"]
    # Bytes downloaded and the size of the parts known so far; the total
    # grows while the model server announces more parts.
    completed: int
    total: int


class PullsOut(BaseModel):
    """The downloads of the language, reading and embedding models."""

    model: PullOut
    ocr: PullOut
    embedding: PullOut


class MeasureGroupOut(BaseModel):
    """The numbers of a look, a layout or a posting in one measured run."""

    name: str
    extractions: int
    precision: float
    recall: float


class MeasureRunOut(BaseModel):
    """One finished run of an extraction measure: numbers only."""

    when: str
    commit: str
    postings: int
    repeat: int
    precision: float
    recall: float
    importance: float
    years: float
    seconds: float
    groups: list[MeasureGroupOut] = []


class MeasureMoveOut(BaseModel):
    """A number that moved past the spread between the last two runs."""

    group: str
    metric: Literal["precision", "recall"]
    before: float
    after: float


class MeasureSetOut(BaseModel):
    """A measured set with its last runs and what moved in the last one."""

    name: str
    startable: bool
    runs: list[MeasureRunOut]
    moved: list[MeasureMoveOut]


class MeasureProgressOut(BaseModel):
    """How far a running measure is, read from its progress line."""

    done: int
    total: int
    left: str
    # The measure waits because a person's request is using the model.
    waiting: bool = False
    # In a run of every set: the set measured now, its place and how many
    # there are. Empty and zero otherwise.
    current: str = ""
    index: int = 0
    sets: int = 0


class MeasureRunStateOut(BaseModel):
    """The measure that runs now, or the last one that ended."""

    state: Literal["idle", "running", "done", "failed", "stopped"]
    set: str
    progress: MeasureProgressOut | None = None


class CheckRunOut(BaseModel):
    """One finished run of the ranking or fairness measure: numbers only."""

    when: str
    commit: str
    seconds: float
    numbers: dict[str, float]


class CheckOut(BaseModel):
    """The ranking or the fairness measure with its last runs."""

    name: str
    runs: list[CheckRunOut]


class MeasuresOut(BaseModel):
    """The quality section of the System page."""

    run: MeasureRunStateOut
    sets: list[MeasureSetOut]
    checks: list[CheckOut] = []
    noise: float
    # False while the language model is not downloaded: no measure can run.
    model_ready: bool = True


class ReaderSignalsOut(BaseModel):
    """The counts of the postings one reader read: sums, never text."""

    read_by: Literal["local", "cloud"]
    postings: int
    items: int
    dropped: int
    excluded: int
    long_names: int
    preferred: int
    groups: int
    empty: int
    no_preferred: int
    reviewed: int
    untouched: int
    removed: int
    added: int
    importance_changed: int
    years_changed: int
    ungrouped: int


class ReadingSignalsOut(BaseModel):
    """How the latest uploaded postings were read."""

    postings: int
    readers: list[ReaderSignalsOut]
    # Why a posting meant for the cloud was read locally, with how often.
    skipped: dict[str, int]
