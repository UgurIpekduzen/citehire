"""The FastAPI application: what the interface needs, and the state it shares.

- postings: `POST /postings` extracts the requirements with the local model
  and keeps the posting; `GET /postings` and `GET /postings/{id}` read
  them back;
- CVs: `POST /cvs/file` reads a CV file with the OCR model, separates its
  identity into the encrypted store and keeps the rest under a pseudonym;
  `GET /cvs` and `GET /cvs/{pseudonym}` read the identity-free content;
  `POST /cvs` (a CV as text) exists only when `config.text_cvs_enabled()`,
  for tests, the demo and the evaluation; both take `source` and
  `posting_id` (a recruiter's CV, or an application for an open posting) and
  `GET /cvs` shows where each came from;
- progress: `GET /postings/{id}/progress` counts the CVs judged so far and
  names the best three among them;
- ranking: `GET /postings/{id}/ranking` judges every CV against the
  requirements and ranks them, each with its quotes (`applicants_only=true`
  keeps the people who applied to the posting; the progress and the card
  take the same query);
- the card: `GET /postings/{id}/candidates/{pseudonym}/card` shows why a
  candidate has its score;
- questions: `POST /postings/{id}/candidates/{pseudonym}/questions` asks
  the critic agent about one candidate; the answer has a quote or it is
  "unknown";
- agent runs: `POST /postings/{id}/agent-runs` lets the agent rank the pool
  through the tools;
- `GET /schedule`: the working week, hours, lunch break, zone and special
  days; `POST /schedule/suggest` gives the free time nearest to a wanted one,
  `PUT /schedule` sets the hours, zone and working days, `PUT
  /schedule/days` and `DELETE /schedule/days/{day}` keep the special days
  (holidays, short days); these three need the API token.
- `POST /cvs/file`: a CV as a file (PDF, PNG or JPEG sent as the body with
  its type), every page read by the OCR model;
- approvals (these need the API token): `POST /approvals` asks to invite a
  candidate, `GET /approvals` lists every request (the audit panel and
  the interview strip), `GET /approvals/page` one page of the list with
  the counts of its filters (the queue), `POST
  /approvals/{id}/decision` approves or rejects, `POST /approvals/{id}/send`
  sends the invitation of an approved request, once; an approval is good
  for `config.APPROVAL_VALID_DAYS` days;
- `DELETE /cvs/{pseudonym}` (needs the API token) erases a candidate: the CV,
  its judgements and, unless `identity=false`, the identity record; the
  requests not yet carried out are closed and the erasure is recorded;
- the team (needs the API token): `GET /team`, `POST /team`, `PUT
  /team/{id}` and `DELETE /team/{id}` keep the hiring team, a short label
  and a role each; a decision, an answer about years and an erasure carry a
  name from this list (`team_name`), a request keeps the list's spelling
  when it names a person of it;
- reserves (need the API token): `PUT` and `DELETE
  /postings/{id}/candidates/{pseudonym}/reserve` set a candidate aside for
  a posting and take them back; a person of the team list and an optional
  note, nothing sent, no score changed, so no approval; the ranking and the
  card carry `reserve`.

The handlers are plain module-level functions that read their services
from `app.state`, so the app can be built with stand-ins in tests
(`create_app`) and with the real model, the real stores and the real mail
settings when run (`create_default_app`). Identity is reached only through
`src/identity/intake` (to take a CV in) and `src/approval` (to open an
identity for an approved action); no response holds a name or a contact
detail of a candidate (the team's labels are the hiring team's own).

Who may call it: the server listens on 127.0.0.1; a request must carry a
Host of 127.0.0.1 or localhost (a foreign name rebound to the loopback is
refused) and a browser page of another site cannot read the answers (CORS
allows the interface's own origin only). The approval endpoints also need
the API token as a bearer token; without a token set they are off.
"""

import hmac
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from email.message import EmailMessage
from functools import partial
from typing import Annotated, Literal
from urllib.parse import unquote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse, RedirectResponse, Response

import config
from src import cloud_reading, tracing
from src.agents import qa, session
from src.api import (
    health,
    limits,
    measure_runs,
    model_pull,
    own_token,
    reading_signals,
    schemas,
    tagger_setup,
)
from src.api.one_at_a_time import OneAtATime
from src.api.repository import (
    SOURCE_APPLICATION,
    SOURCE_RECRUITER,
    Member,
    PendingCv,
    Repository,
    Reserve,
    StoredPosting,
    TeamError,
    hash_of,
)
from src.approval import audit, invitation, meeting, queue
from src.approval.log import Request as ApprovalRequest
from src.approval.schedule import (
    Schedule,
    ScheduleError,
    SpecialDay,
    clock_text,
)
from src.approval.service import (
    MAX_MINUTES,
    MIN_MINUTES,
    ApprovalError,
    ApprovalService,
    Interview,
    LinkGoneError,
    LinkNotYetError,
    NotFoundError,
    StateError,
    clean_text,
)
from src.guardrails import profile
from src.guardrails.profile import FieldNotAllowedError
from src.guardrails.protected import protected_categories
from src.identity import intake, tagger
from src.knowledge import (
    job_posting,
    judgement_stamp,
    ocr,
    ollama,
    ranking,
    requirement_match,
    years_check,
)
from src.knowledge.job_posting import Requirement
from src.tools import card

Extractor = Callable[[str], job_posting.Extraction]
Judge = Callable[[list[Requirement], str], requirement_match.CvResult]
Asker = Callable[[Mapping[str, str], str, str], Awaitable[qa.Answer]]
AgentRanker = Callable[
    [Mapping[str, str], Mapping[str, str], str], Awaitable[session.RankRun]
]
Deliver = Callable[[EmailMessage], None]
ReadFiles = Callable[[list[bytes]], list[ocr.Outcome]]


@dataclass
class Services:
    """What the handlers need, set once when the app is made."""

    identities: intake.Store
    repository: Repository
    extractor: Extractor
    judge: Judge
    approvals: ApprovalService
    asker: Asker = session.ask
    agent_ranker: AgentRanker = session.rank
    deliver: Deliver = invitation.smtp_send
    # Reads CV files (PDF, PNG, JPEG) into text; tests give a stand-in that
    # does not ask the OCR model.
    read_files: ReadFiles = ocr.read_many
    probes: health.Probes = health.REAL
    token: str | None = None
    owned: list = field(default_factory=list)
    # Keeps two requests from judging the same CV side by side.
    judging: OneAtATime = field(default_factory=OneAtATime)
    # The downloads of the two models started on the System page.
    pulls: model_pull.Puller = field(default_factory=model_pull.Puller)
    # The extraction measures started on the System page.
    measures: measure_runs.Measurer = field(
        default_factory=measure_runs.Measurer
    )
    # The reading of postings in the cloud. None, as in every test and
    # measure, means the application cannot use it at all.
    cloud: cloud_reading.CloudReading | None = None
    # The install and the server of the name tagger. None, as in every test
    # and measure, means the application installs and starts nothing.
    tagger: tagger_setup.Tagger | None = None
    # The failed attempts at the withdrawal route (see `limits.py`).
    withdraw_limit: limits.AttemptWindow = field(
        default_factory=lambda: limits.AttemptWindow(
            config.WITHDRAW_FAILURES, config.WITHDRAW_WINDOW_SECONDS
        )
    )

    def close(self) -> None:
        """Close the stores this app opened itself."""
        if self.tagger is not None:
            self.tagger.stop()
        for store in self.owned:
            store.close()


class RequirementsChangedError(Exception):
    """The list a ranking was started with is not the posting's any more."""


class PostingJudge:
    """A judge that remembers its answers for one posting.

    Asking for the same ranking again must not ask the model again; the
    answers are kept in the repository, keyed by posting and CV content.
    """

    def __init__(self, posting_id: str, services: Services) -> None:
        """Remember the posting and the services to use."""
        self.posting_id = posting_id
        self.services = services

    def __call__(
        self, requirements: list[Requirement], cv: str
    ) -> requirement_match.CvResult:
        """Return the judgements of a CV, from memory when they exist.

        A request that finds another one judging this CV waits and takes
        its answer. A request whose list was replaced meanwhile stops: its
        answers would count for nothing and must not be kept.

        Raises:
            RequirementsChangedError: The posting has another list now.
        """
        repository = self.services.repository
        kept = repository.get_judgement(self.posting_id, cv)
        if kept is not None:
            return kept
        with self.services.judging.of((self.posting_id, hash_of(cv))):
            if not repository.asks_for(self.posting_id, requirements):
                raise RequirementsChangedError
            kept = repository.get_judgement(self.posting_id, cv)
            if kept is None:
                kept = self.services.judge(requirements, cv)
                repository.save_if_held(
                    self.posting_id, cv, kept, requirements
                )
        return kept


router = APIRouter()
# Routes that are not part of the application (see config.TEXT_CVS_VARIABLE).
text_router = APIRouter()

# The tag of the routes whose replies are about candidates. Their replies
# pass the field allow-list of the legal profile before they leave
# (screen_replies); a test checks that every route that returns a
# pseudonym carries the tag.
CANDIDATE_DATA = "candidate-data"


def get_services(request: Request) -> Services:
    """Return the services of the running app."""
    return request.app.state.services


ServicesDep = Annotated[Services, Depends(get_services)]


def require_token(
    services: ServicesDep,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Let a request through only with the API token as a bearer token."""
    if services.token is None:
        raise HTTPException(
            503, "approvals are off: the API was started without a token"
        )
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(given.encode(), services.token.encode()):
        raise HTTPException(401, "the approval endpoints need the API token")


Approver = Depends(require_token)


def model_error(error: ollama.OllamaError) -> HTTPException:
    """Turn a model server problem into an HTTP error."""
    if isinstance(error, ollama.PromptTooLongError):
        return HTTPException(413, str(error))
    if isinstance(error, ollama.TruncatedPromptError):
        return HTTPException(502, str(error))
    return HTTPException(503, str(error))


def approval_error(error: ApprovalError) -> HTTPException:
    """Turn a refused approval step into an HTTP error."""
    if isinstance(error, NotFoundError):
        return HTTPException(404, str(error))
    if isinstance(error, StateError):
        return HTTPException(409, str(error))
    return HTTPException(422, str(error))


def team_name(services: Services, given: str, label: str) -> str:
    """Return the team list's spelling of a name, or refuse it.

    A decision, an answer about years and an erasure carry a person of the
    hiring team: a name not on the list is refused (422), and with an empty
    list nothing is taken (409), so a fresh install asks for the team
    first. The list's spelling is what the record keeps, so "ayse" and
    "Ayse" are one person in the audit and in the rule that the one who
    asked does not decide. This tells people apart; it does not prove who
    is at the keyboard.
    """
    try:
        text = clean_text(label, given)
    except ApprovalError as error:
        raise approval_error(error) from error
    member = services.repository.member_named(text)
    if member is not None:
        return member.name
    if not services.repository.team():
        raise HTTPException(
            409, "the team list is empty: add the people of the hiring team"
        )
    raise HTTPException(422, f"{label} is not on the team list")


def asked_by(services: Services, given: str) -> str:
    """Return who asks: the team's spelling of a person, else as given.

    A request may come from a program ("interface", "agent"), so a name
    not on the list is kept as written; the decision is what must carry a
    person of the team.
    """
    member = services.repository.member_named(given)
    return given if member is None else member.name


def member_out(member: Member) -> schemas.MemberOut:
    """Describe a person of the team."""
    return schemas.MemberOut(id=member.id, name=member.name, role=member.role)


def member_text(body: schemas.MemberIn) -> tuple[str, str]:
    """Return the name and role of a person, checked like approval text."""
    try:
        return clean_text("name", body.name), clean_text("role", body.role)
    except ApprovalError as error:
        raise approval_error(error) from error


def posting_out(posting_id: str, stored: StoredPosting) -> schemas.PostingOut:
    """Describe a stored posting and its extraction."""
    extraction = stored.extraction
    return schemas.PostingOut(
        posting_id=posting_id,
        text=stored.text,
        approved=stored.approved,
        weights=schemas.WeightsOut(
            required=ranking.DEFAULT_WEIGHTS.required,
            preferred=ranking.DEFAULT_WEIGHTS.preferred,
            similarity=ranking.DEFAULT_WEIGHTS.similarity,
        ),
        title=extraction.title,
        requirements=[
            schemas.RequirementOut(**r.model_dump())
            for r in extraction.requirements
        ],
        excluded=[
            schemas.ExcludedOut(
                skill=e.requirement.skill,
                categories=list(e.categories),
                quote=e.requirement.quote,
            )
            for e in extraction.excluded
        ],
        dropped=[
            schemas.DroppedOut(skill=d.skill, reason=d.reason)
            for d in extraction.dropped
        ],
    )


# What a person types about a candidate comes in headers, never in the
# address, which servers write to their logs. A name may hold any letter,
# so the values are percent-encoded.
IDENTITY_HEADERS = (
    "X-Candidate-Name",
    "X-Candidate-Email",
    "X-Candidate-Phone",
)
IDENTITY_LIMITS = (120, 200, 40)


def typed_value(raw: str, limit: int) -> str | None:
    """Decode one identity header, or refuse it without repeating it."""
    value = unquote(raw).strip()
    if len(value) > limit or not value.isprintable():
        raise HTTPException(422, "an identity header is not readable")
    return value or None


def typed_identity(
    x_candidate_name: Annotated[str, Header()] = "",
    x_candidate_email: Annotated[str, Header()] = "",
    x_candidate_phone: Annotated[str, Header()] = "",
) -> intake.Known | None:
    """Read the identity headers; None when none was sent."""
    values = [
        typed_value(raw, limit)
        for raw, limit in zip(
            (x_candidate_name, x_candidate_email, x_candidate_phone),
            IDENTITY_LIMITS,
            strict=True,
        )
    ]
    return intake.Known(*values) if any(values) else None


KnownDep = Annotated[intake.Known | None, Depends(typed_identity)]


def stored_posting(posting_id: str, services: Services) -> StoredPosting:
    """Return a posting or answer 404."""
    stored = services.repository.get_posting(posting_id)
    if stored is None:
        raise HTTPException(404, "no posting with this id")
    return stored


def pool_for(
    posting_id: str, services: Services, applicants_only: bool
) -> dict[str, str]:
    """Return the CVs a ranking covers: all, or the applicants' only."""
    cvs = services.repository.cvs()
    if not applicants_only:
        return cvs
    applied = services.repository.applicants(posting_id)
    return {p: c for p, c in cvs.items() if p in applied}


def person_checks(
    posting_id: str,
    repository: Repository,
    pseudonym: str,
    content: str,
    result: requirement_match.CvResult,
) -> requirement_match.CvResult:
    """Lay a person's answers over the judgements of one candidate."""
    return years_check.applied(
        result, repository.checks(posting_id, pseudonym, content)
    )


def waiting_checks(repository: Repository, pseudonym: str) -> str:
    """Say why an invitation may not go yet, or "".

    Looks at every posting this candidate was judged for with the judge and
    the requirements of today; a candidate not judged waits for nothing.
    """
    content = repository.cvs().get(pseudonym)
    if content is None:
        return ""
    found = []
    for posting_id in repository.posting_ids():
        stored = repository.get_posting(posting_id)
        read = ranking.judged_text(stored.text, content)
        kept = repository.get_judgement(posting_id, read)
        if kept is None:
            continue
        shown = person_checks(
            posting_id, repository, pseudonym, read, kept
        ).judgements
        found += [
            f"{j.skill} ({posting_id})"
            for j in shown
            if years_check.pending(j)
        ]
    if not found:
        return ""
    return (
        "years wait for a person's check on the candidate card: "
        + ", ".join(found)
    )


def ranked_pool(
    posting_id: str, services: Services, applicants_only: bool = False
) -> tuple[StoredPosting, list[Requirement], list[ranking.Ranked]]:
    """Judge and rank the pool for a posting (the whole pool by default)."""
    stored = stored_posting(posting_id, services)
    requirements = list(stored.extraction.requirements)
    candidates = [
        ranking.Candidate(pseudonym, content)
        for pseudonym, content in pool_for(
            posting_id, services, applicants_only
        ).items()
    ]
    try:
        # A measure of the extraction waits while the model judges.
        with services.measures.activity.hold():
            ranked = ranking.rank_pool(
                stored.text,
                requirements,
                candidates,
                PostingJudge(posting_id, services),
                adjust=partial(person_checks, posting_id, services.repository),
            )
    except ollama.OllamaError as error:
        raise model_error(error) from error
    except RequirementsChangedError as error:
        raise HTTPException(
            409, "the requirements changed while the pool was judged"
        ) from error
    return stored, requirements, ranked


def judgement_out(
    requirement: Requirement, judgement: requirement_match.Judgement
) -> schemas.JudgementOut:
    """Describe one judgement with the importance of its requirement."""
    return schemas.JudgementOut(
        skill=judgement.skill,
        importance=requirement.importance,
        group=requirement.group,
        status=judgement.status,
        quote=judgement.quote,
        note=judgement.note,
    )


def iso(moment: float | None) -> str | None:
    """Write a moment kept as seconds since 1970 as UTC ISO 8601."""
    if moment is None:
        return None
    return datetime.fromtimestamp(moment, UTC).isoformat()


def approval_out(request: ApprovalRequest) -> schemas.ApprovalOut:
    """Describe a request for approval."""
    return schemas.ApprovalOut(
        requested_at=iso(request.requested_at) or "",
        decided_at=iso(request.decided_at),
        completed_at=iso(request.completed_at),
        id=request.id,
        pseudonym=request.pseudonym,
        action=request.action,
        requested_by=request.requested_by,
        reason=request.reason,
        status=request.status,
        decided_by=request.decided_by,
        note=request.note,
        starts_at=request.starts_at,
        minutes=request.minutes,
        location=request.location,
        language=request.language,
        own_server=meeting.on_server(request.location),
        sent=request.completed_at is not None,
        parent_id=request.parent_id,
    )


def posting_title(services: Services, posting_id: str | None) -> str | None:
    """Return the job title of a posting, or None when there is none."""
    if not posting_id:
        return None
    stored = services.repository.get_posting(posting_id)
    return stored.extraction.title if stored else None


def interview_out(
    found: Interview, title: str | None = None
) -> schemas.InterviewOut:
    """Describe an interview: a sent invitation and its changes."""
    return schemas.InterviewOut(
        id=found.id,
        pseudonym=found.pseudonym,
        reason=found.reason,
        language=found.language,
        starts_at=found.starts_at,
        minutes=found.minutes,
        location=found.location,
        own_server=meeting.on_server(found.location),
        state=found.state,
        changes=found.changes,
        sent_at=iso(found.sent_at) or "",
        open_change=(
            approval_out(found.open_change) if found.open_change else None
        ),
        posting_id=found.posting_id,
        posting_title=title,
    )


def wants_online(asked: bool | None) -> bool:
    """Say whether a request is for an online meeting (left out: when on)."""
    return meeting.signed() if asked is None else asked


def schedule_out(plan: Schedule, country: str) -> schemas.ScheduleOut:
    """Describe the working hours and today's offset of their clock."""
    offset = plan.local(datetime.now(UTC)).utcoffset()
    return schemas.ScheduleOut(
        work_start=clock_text(plan.work_start),
        work_end=clock_text(plan.work_end),
        lunch_start=clock_text(plan.lunch_start),
        lunch_end=clock_text(plan.lunch_end),
        timezone=plan.zone_name,
        work_days=list(plan.work_days),
        min_notice_days=config.MIN_NOTICE_DAYS,
        country=country,
        online_meetings=meeting.signed(),
        special_days=[
            schemas.SpecialDayOut(
                day=each.day.isoformat(),
                name=each.name,
                kind=each.kind,
                ends_at=clock_text(each.ends_at) if each.ends_at else None,
                official=each.official,
                name_en=each.name_en,
            )
            for each in plan.special_days
        ],
        offset=plan.now_offset(),
        offset_minutes=int(offset.total_seconds() // 60) if offset else 0,
    )


@router.get("/schedule", response_model=schemas.ScheduleOut)
def read_schedule(services: ServicesDep) -> schemas.ScheduleOut:
    """Give the working week, hours, lunch break, zone and special days.

    Open to read: it holds no candidate data, and the screens use it to
    draw the calendar and to say what a refused time breaks.
    """
    return schedule_out(
        services.approvals.schedule, services.approvals.country
    )


@router.put(
    "/schedule", response_model=schemas.ScheduleOut, dependencies=[Approver]
)
def change_schedule(
    body: schemas.ScheduleIn, services: ServicesDep
) -> schemas.ScheduleOut:
    """Set new working hours, lunch break, zone, days (needs the token).

    They count for every meeting planned from now on; meetings already
    planned are not looked at again. A zone name, if given, changes the
    clock the hours are read on; left out, the zone stays.
    """
    zone = services.approvals.schedule.zone
    if body.timezone is not None:
        try:
            zone = ZoneInfo(body.timezone) if body.timezone else None
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(422, "the time zone is not known") from None
    try:
        plan = Schedule(
            *(
                time.fromisoformat(value)
                for value in (
                    body.work_start,
                    body.work_end,
                    body.lunch_start,
                    body.lunch_end,
                )
            ),
            zone=zone,
            work_days=(
                tuple(sorted(set(body.work_days)))
                if body.work_days is not None
                else services.approvals.schedule.work_days
            ),
        )
    except ScheduleError as error:
        raise HTTPException(422, str(error)) from None
    saved = services.approvals.set_schedule(plan)
    if body.country is not None:
        try:
            services.approvals.set_country(body.country)
        except ScheduleError as error:
            raise HTTPException(422, str(error)) from None
        saved = services.approvals.schedule
    return schedule_out(saved, services.approvals.country)


@router.post(
    "/schedule/suggest",
    response_model=schemas.SuggestOut,
    dependencies=[Approver],
)
def suggest_time(
    body: schemas.SuggestIn, services: ServicesDep
) -> schemas.SuggestOut:
    """Give the free time nearest to a wanted one (needs the API token).

    The time itself when it fits; otherwise the nearest start on the
    quarter hour, before or after, in the working hours and clear of the
    lunch break, the holidays and the other interviews. With `min_days`
    nothing earlier than that many days from now is given. Nothing is
    requested or kept.
    """
    if body.starts_at.tzinfo is None:
        raise HTTPException(422, "starts_at needs a timezone")
    if not MIN_MINUTES <= body.minutes <= MAX_MINUTES:
        raise HTTPException(
            422, f"minutes must be from {MIN_MINUTES} to {MAX_MINUTES}"
        )
    found = services.approvals.suggest(
        body.starts_at,
        body.minutes,
        skip_chain=body.interview_id,
        not_before=(
            datetime.now(UTC) + timedelta(days=body.min_days)
            if body.min_days
            else None
        ),
    )
    return schemas.SuggestOut(starts_at=found.isoformat() if found else None)


@router.put(
    "/schedule/days",
    response_model=schemas.ScheduleOut,
    dependencies=[Approver],
)
def put_special_day(
    body: schemas.SpecialDayIn, services: ServicesDep
) -> schemas.ScheduleOut:
    """Add a holiday or a short day, or replace the one of that date.

    Needs the API token. A short day needs the time it ends; a holiday has
    none. An official day cannot be replaced. Meetings already planned for
    the date are not looked at again.
    """
    try:
        day = SpecialDay(
            body.day,
            body.name,
            body.kind,
            time.fromisoformat(body.ends_at) if body.ends_at else None,
        )
    except ScheduleError as error:
        raise HTTPException(422, str(error)) from None
    try:
        return schedule_out(
            services.approvals.set_special_day(day),
            services.approvals.country,
        )
    except ScheduleError as error:
        raise HTTPException(422, str(error)) from None


@router.delete(
    "/schedule/days/{day}",
    response_model=schemas.ScheduleOut,
    dependencies=[Approver],
)
def delete_special_day(
    day: date, services: ServicesDep
) -> schemas.ScheduleOut:
    """Remove the special day of a date (needs the API token).

    An official holiday cannot be removed.
    """
    try:
        plan = services.approvals.remove_special_day(day)
    except ScheduleError as error:
        raise HTTPException(422, str(error)) from None
    if plan is None:
        raise HTTPException(404, "no special day on this date")
    return schedule_out(plan, services.approvals.country)


@router.get("/health", response_model=schemas.HealthOut)
def read_health(services: ServicesDep) -> dict:
    """Say whether the system and what it stands on are up.

    Asks the model server, MailDev and Phoenix at once, each for at most
    two seconds, so the answer is quick even when one of them is down. A
    down optional service makes the status "degraded", a down core one
    "down". The answer holds names, counts and settings only.
    """
    return health.collect(services, services.probes)


@router.get("/models/pulls", response_model=schemas.PullsOut)
def read_pulls(services: ServicesDep) -> dict:
    """Say how far the downloads of the two models got.

    Holds the model names and byte counts only; no token is needed, as the
    health answer says as much.
    """
    return services.pulls.states()


@router.post(
    "/models/{role}/pull",
    response_model=schemas.PullOut,
    dependencies=[Approver],
)
def start_pull(role: Literal["model", "ocr"], services: ServicesDep) -> dict:
    """Start downloading the language model or the reading model.

    The role names one of the two models of the configuration, never a
    name a caller chose. Needs the token: a download of gigabytes is not
    started by any page that can reach the API.
    """
    return services.pulls.start(role)


@router.get(
    "/measures", response_model=schemas.MeasuresOut, dependencies=[Approver]
)
def read_measures(services: ServicesDep) -> dict:
    """Give the history of the extraction measures and the run that goes on.

    Numbers only: the history holds no posting text, skill name or quote.
    Needs the token, as it says how well the extraction reads real postings.
    """
    return services.measures.state()


@router.post(
    "/measures/{name}/start",
    response_model=schemas.MeasureRunStateOut,
    dependencies=[Approver],
)
def start_measure(
    name: Literal[
        "dev",
        "general",
        "real",
        "layouts",
        "trends",
        "all",
        "match",
        "fairness",
    ],
    services: ServicesDep,
) -> dict:
    """Start a measure on the local model.

    The name picks one of the sets of `measure_runs.SPECS`, every one of
    them one after the other, or the ranking or fairness measure of
    `measure_runs.CHECKS`, never an argument. 409 with `running` while a
    measure goes on, `busy` while a ranking or a CV read uses the model,
    `missing` when the set's file is not there (the run of all skips such a
    set). The measure never carries a cloud key.
    """
    try:
        services.measures.start(name)
    except measure_runs.NotStartedError as refused:
        raise HTTPException(409, refused.code) from refused
    return services.measures.state()["run"]


@router.post(
    "/measures/stop",
    response_model=schemas.MeasureRunStateOut,
    dependencies=[Approver],
)
def stop_measure(services: ServicesDep) -> dict:
    """End the measure that runs now, if one does.

    The measure ends without writing a line of numbers to the history.
    Needs the token, as starting one does.
    """
    services.measures.stop()
    return services.measures.state()["run"]


@router.get(
    "/reading-signals",
    response_model=schemas.ReadingSignalsOut,
    dependencies=[Approver],
)
def read_signals(services: ServicesDep) -> dict:
    """Add up how the latest postings were read and corrected.

    Numbers only. Needs the token, as the measures do.
    """
    rows = services.repository.reading_signals(config.SIGNAL_WINDOW)
    return reading_signals.summary(rows)


@router.post("/postings", response_model=schemas.PostingOut)
def upload_posting(
    body: schemas.TextIn,
    services: ServicesDep,
    authorization: Annotated[str | None, Header()] = None,
) -> schemas.PostingOut:
    """Extract the requirements of a posting and keep the posting.

    While an upload would be read in the cloud it needs the API token: it
    spends the person's key, and any program on the machine could ask for
    it (2026-12-08). Read by the local model it needs none.
    """
    if reads_in_cloud(services):
        require_token(services, authorization)
    try:
        with services.measures.activity.hold():
            if services.cloud is None:
                reading = cloud_reading.Reading(
                    services.extractor(body.text), "local"
                )
            else:
                reading = services.cloud.extract(body.text, services.extractor)
    except ollama.OllamaError as error:
        raise model_error(error) from error
    except job_posting.ExtractionError as error:
        raise HTTPException(502, str(error)) from error
    extraction = reading.extraction
    posting_id = services.repository.add_posting(body.text, extraction)
    services.repository.note_reading(
        posting_id,
        reading.read_by,
        reading.skipped,
        reading_signals.of_reading(extraction),
    )
    answer = posting_out(posting_id, StoredPosting(body.text, extraction))
    return answer.model_copy(
        update={"read_by": reading.read_by, "cloud_skipped": reading.skipped}
    )


def reads_in_cloud(services: Services) -> bool:
    """Tell whether an upload now would be sent to the cloud model."""
    cloud = services.cloud
    return cloud is not None and cloud.enabled() and not config.cloud_paused()


def cloud_of(services: Services) -> cloud_reading.CloudReading:
    """Return the cloud reading, or say that this app has none."""
    if services.cloud is None:
        raise HTTPException(404, "this application has no cloud reading")
    return services.cloud


@router.get("/cloud-reading", response_model=schemas.CloudReadingOut)
def cloud_state(services: ServicesDep) -> dict:
    """Tell whether postings are read in the cloud.

    No token: the posting screen must say where the text goes, and whether
    it has to ask for the token, before a person gave one. The answer holds
    no key; changing the setting needs the token.
    """
    return cloud_of(services).state()


@router.put(
    "/cloud-reading",
    response_model=schemas.CloudReadingOut,
    dependencies=[Approver],
)
def change_cloud(body: schemas.CloudReadingIn, services: ServicesDep) -> dict:
    """Turn the cloud reading of postings on or off, or set its key.

    Needs the token: it decides where the text of a posting goes. 409 when
    it is turned on with no key.
    """
    cloud = cloud_of(services)
    try:
        cloud.update(body.enabled, body.key)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return cloud.state()


@router.delete(
    "/cloud-reading/key",
    response_model=schemas.CloudReadingOut,
    dependencies=[Approver],
)
def forget_cloud_key(services: ServicesDep) -> dict:
    """Erase the key and turn the cloud reading off. Needs the token."""
    cloud = cloud_of(services)
    cloud.forget_key()
    return cloud.state()


def tagger_of(services: Services) -> tagger_setup.Tagger:
    """Return the tagger's setup, or say that this app has none."""
    if services.tagger is None:
        raise HTTPException(404, "this application has no tagger setup")
    return services.tagger


@router.get(
    "/tagger", response_model=schemas.TaggerOut, dependencies=[Approver]
)
def tagger_state(services: ServicesDep) -> dict:
    """Tell whether the name tagger is installed, on and answering."""
    return tagger_of(services).state()


@router.post(
    "/tagger/install",
    response_model=schemas.TaggerOut,
    dependencies=[Approver],
)
def install_tagger(services: ServicesDep) -> dict:
    """Start installing the name tagger. Needs the token.

    The route takes no input, so a caller cannot choose what is fetched.
    409 when it is installed or an install runs.
    """
    setup = tagger_of(services)
    try:
        setup.start_install()
    except tagger_setup.RefusedError as refused:
        raise HTTPException(409, refused.code) from refused
    return setup.state()


@router.put(
    "/tagger", response_model=schemas.TaggerOut, dependencies=[Approver]
)
def switch_tagger(body: schemas.TaggerIn, services: ServicesDep) -> dict:
    """Turn the name tagger on or off. Needs the token.

    409 with `missing` when it is not installed and `fixed` when the
    installation keeps it on.
    """
    setup = tagger_of(services)
    try:
        setup.switch(body.enabled)
    except tagger_setup.RefusedError as refused:
        raise HTTPException(409, refused.code) from refused
    return setup.state()


@router.get("/postings", response_model=list[schemas.PostingSummary])
def list_postings(services: ServicesDep) -> list[schemas.PostingSummary]:
    """List the postings that were uploaded."""
    found = []
    for posting_id in services.repository.posting_ids():
        stored = services.repository.get_posting(posting_id)
        if stored is not None:
            found.append(
                schemas.PostingSummary(
                    posting_id=posting_id,
                    title=stored.extraction.title,
                    requirements=len(stored.extraction.requirements),
                    approved=stored.approved,
                )
            )
    return found


@router.get("/postings/{posting_id}", response_model=schemas.PostingOut)
def read_posting(posting_id: str, services: ServicesDep) -> schemas.PostingOut:
    """Return a posting with the requirements extracted from it."""
    return posting_out(posting_id, stored_posting(posting_id, services))


@router.put(
    "/postings/{posting_id}/requirements", response_model=schemas.PostingOut
)
def confirm_requirements(
    posting_id: str, body: schemas.RequirementsIn, services: ServicesDep
) -> schemas.PostingOut:
    """Keep the requirement list a person confirmed or corrected.

    The list replaces the extracted one and is the only measure of the
    evaluation from then on. A requirement that touches a protected
    attribute is refused here as it is dropped at extraction: the rule is
    in code, for what a person types as well as for what the model finds.
    """
    stored = stored_posting(posting_id, services)
    requirements = []
    seen: set[str] = set()
    for item in body.requirements:
        skill = item.skill.strip()
        if not skill:
            raise HTTPException(422, "a requirement needs a name")
        if skill.casefold() in seen:
            raise HTTPException(422, f"{skill!r} is listed twice")
        seen.add(skill.casefold())
        quote = (item.quote or "").strip() or skill
        categories = protected_categories(f"{quote} {skill}")
        if categories:
            raise HTTPException(
                422,
                f"{skill!r} touches a protected attribute "
                f"({', '.join(categories)}) and cannot be a requirement",
            )
        requirements.append(
            Requirement(
                skill=skill,
                importance=item.importance,
                min_years=item.min_years,
                quote=quote,
                group=item.group,
            )
        )
    kept = services.repository.replace_requirements(posting_id, requirements)
    if kept is None:
        raise HTTPException(404, "no posting with this id")
    # Until the first confirmation the stored list is the reader's own.
    if not stored.approved:
        services.repository.note_review(
            posting_id,
            reading_signals.corrections(
                stored.extraction.requirements, requirements
            ),
        )
    return posting_out(posting_id, kept)


# Twice what the window holds in characters: past this the text cannot fit
# even with every identity line gone, so it is refused before it is read.
RAW_CV_CHARS = int(2 * config.LLM_CONTEXT_LENGTH * ollama.CHARS_PER_TOKEN)

# Where a CV came from, in the query of an upload. An unknown source is a 422
# by itself; the posting is checked in `check_origin`.
SourceQuery = Annotated[Literal["recruiter", "application"], Query()]
PostingQuery = Annotated[str, Query(pattern=r"^[A-Za-z0-9_-]{0,40}$")]
# The version of the consent text an applicant agreed to, as the site that
# showed it names it; the API keeps the label, not the text.
ConsentQuery = Annotated[str, Query(pattern=r"^[A-Za-z0-9._-]{0,20}$")]


def check_origin(
    source: str,
    posting_id: str,
    consent: str,
    services: Services,
    known: intake.Known | None = None,
) -> None:
    """Refuse an origin that makes no sense before any work is done.

    A recruiter's CV is tied to no posting and carries no consent; an
    application names a posting a person has confirmed the requirements of
    (a draft is not open) and the version of the consent text the person
    agreed to.
    """
    if source == SOURCE_RECRUITER:
        if posting_id or consent:
            raise HTTPException(
                422,
                "a CV a recruiter adds is tied to no posting and no consent",
            )
        return
    if not posting_id:
        raise HTTPException(422, "an application names the posting")
    if not consent:
        raise HTTPException(
            422, "an application names the consent text the person agreed to"
        )
    stored = services.repository.get_posting(posting_id)
    if stored is None or not stored.approved:
        raise HTTPException(404, "no open posting with this id")
    # A person who applies says who they are, as on any job site: the name
    # is cut from the CV as given and not guessed from its first lines.
    if known is None or not known.name or "@" not in (known.email or ""):
        raise HTTPException(
            422, "an application needs the candidate's name and e-mail"
        )


def add_cv_text(
    text: str,
    services: Services,
    source: str = SOURCE_RECRUITER,
    posting_id: str = "",
    consent: str = "",
    known: intake.Known | None = None,
    partly_read: bool = False,
    dates_apart: bool = False,
) -> schemas.CvOut:
    """Check a CV's text, separate its identity and keep the rest.

    The one path every CV takes, read from a file by the OCR model or (for
    tests and the demo) sent as text, so both meet the same length check,
    pool ceiling and identity separation. The way it came in (a recruiter
    or an application for a posting) is noted for every outcome, so a
    person who applies to a second posting gets a second note, and a code to
    withdraw is handed out only with the first note for a posting. An
    application that matches a person already in the pool changes nothing
    else (`join_application`).
    """
    check_origin(source, posting_id, consent, services, known)
    # A cheap ceiling first, so the separation never reads a huge text; then
    # the exact check on the text the model will get. Identity lines and
    # links shrink to a placeholder, so the raw text is not the measure.
    if len(text) > RAW_CV_CHARS:
        raise HTTPException(413, "this CV is too long to be read")
    try:
        prepared = intake.prepare(text, known)
    except tagger.TaggerError as error:
        raise HTTPException(503, str(error)) from error
    except intake.IdentityLeftError as error:
        raise HTTPException(422, str(error)) from error
    reason = requirement_match.too_long(prepared.content)
    if reason:
        raise HTTPException(413, f"this CV is too long to be read: {reason}")
    if len(services.repository.all_cvs()) >= config.MAX_POOL_CVS:
        raise HTTPException(
            409, f"the pool holds at most {config.MAX_POOL_CVS} CVs"
        )
    taken = intake.take_in(text, services.identities, prepared)
    before = services.repository.get_cv(taken.pseudonym)
    held = services.repository.identity_statuses().get(taken.pseudonym)
    if source == SOURCE_APPLICATION and before is not None:
        newer = PendingCv(
            taken.pseudonym,
            taken.content,
            posting_id,
            datetime.now(UTC).isoformat(timespec="seconds"),
            taken.status,
            partly_read,
            dates_apart,
        )
        return join_application(
            newer, before == taken.content, held, services, consent
        )
    if before != taken.content:
        services.repository.add_cv(taken.pseudonym, taken.content)
    status = taken.status
    # The same text confirmed once stays confirmed.
    if before == taken.content and held == intake.CONFIRMED:
        status = held
    services.repository.set_identity_status(taken.pseudonym, status)
    # What the latest reading of the file found; a whole one clears it.
    services.repository.set_partly_read(taken.pseudonym, partly_read)
    services.repository.set_dates_apart(taken.pseudonym, dates_apart)
    confirmed_as = status
    code = services.repository.add_origin(
        taken.pseudonym, source, posting_id, consent
    )
    if before == taken.content:
        status = "unchanged"
    else:
        status = "updated" if before is not None else "added"
    return schemas.CvOut(
        pseudonym=taken.pseudonym,
        status=status,
        identity=confirmed_as,
        partly_read=partly_read,
        dates_apart=dates_apart,
        withdraw_code=code or None,
    )


def join_application(
    newer: PendingCv,
    same: bool,
    held: str | None,
    services: Services,
    consent: str,
) -> schemas.CvOut:
    """Note an application of a person already in the pool, and no more.

    Whoever applies shows a name and an e-mail address and nothing proves
    the address is theirs, so the CV kept for the person, its marks and
    its identity status stay as they are, and the code handed out takes
    back this application only, never the person (a red team of 2026-12-02
    erased a person and replaced their CV with a name and an address). A
    text that differs ("kept") waits for a person, who takes it in place of
    the kept one or turns it down (`POST /cvs/{pseudonym}/pending`); no
    ranking, card or model reads it before.
    """
    pseudonym = newer.pseudonym
    if not same:
        services.repository.set_pending(newer)
    code = services.repository.add_origin(
        pseudonym, SOURCE_APPLICATION, newer.posting_id, consent, whole=False
    )
    marks = services.repository
    return schemas.CvOut(
        pseudonym=pseudonym,
        status="unchanged" if same else "kept",
        # As the pool lists a CV kept from before the statuses.
        identity=held or "guessed",
        partly_read=pseudonym in marks.partly_read(),
        dates_apart=pseudonym in marks.dates_apart(),
        withdraw_code=code or None,
    )


@text_router.post(
    "/cvs",
    response_model=schemas.CvOut,
    response_model_exclude_none=True,
    tags=[CANDIDATE_DATA],
)
def upload_cv(
    body: schemas.TextIn,
    services: ServicesDep,
    source: SourceQuery = SOURCE_RECRUITER,
    posting_id: PostingQuery = "",
    consent: ConsentQuery = "",
    known: KnownDep = None,
) -> schemas.CvOut:
    """Separate the identity of a CV sent as text, keep the rest.

    Not part of the application: only mounted for tests, the demo and the
    evaluation, so that the CV text of a real pool comes from the OCR model
    alone (`POST /cvs/file`).

    A person already in the pool (same e-mail or phone and the same
    identity values) keeps the pseudonym: the same CV is not added twice
    and a changed CV replaces the old text, unless it comes as an
    application (see `POST /cvs/file`).
    """
    return add_cv_text(body.text, services, source, posting_id, consent, known)


# The types a CV file may be sent as. The body is the file itself, not a
# form: a page of another site can send a form or plain text without asking
# first, but not these types, so its browser must ask first (a preflight),
# and the CORS rules refuse it.
FILE_TYPES = ("application/pdf", "image/png", "image/jpeg")


async def read_limited(request: Request) -> bytes:
    """Read the body of a request, refusing more than the file ceiling."""
    limit = config.OCR_MAX_FILE_BYTES
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise HTTPException(413, f"the file is over {limit} bytes")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, f"the file is over {limit} bytes")
    return bytes(data)


@router.post(
    "/cvs/file",
    response_model=schemas.CvOut,
    response_model_exclude_none=True,
    tags=[CANDIDATE_DATA],
)
async def upload_cv_file(
    request: Request,
    services: ServicesDep,
    source: SourceQuery = SOURCE_RECRUITER,
    posting_id: PostingQuery = "",
    consent: ConsentQuery = "",
    known: KnownDep = None,
) -> schemas.CvOut:
    """Read a CV file (PDF, PNG or JPEG) with the OCR model and add it.

    The body is the file, sent with its type as the Content-Type. Every
    page is drawn as an image and read by the OCR model (a PDF's own text
    layer is never used), which takes a few seconds a page. The text then
    meets the length check, pool ceiling and identity separation. Errors say
    why and never hold the CV's text: 415 for another type, 413 for a file
    over the ceiling or a text too long, 422 for a broken, protected or too
    long PDF or an image with no text, 503 when the OCR model does not
    answer.

    Where the CV came from is told in the query: `source=recruiter` (the
    default, a CV a recruiter holds) or
    `source=application&posting_id=...&consent=...` (a candidate applying to
    an open posting, with the version of the consent text they agreed to;
    404 when there is no such posting, 422 when the posting or the consent
    is missing or a recruiter's CV names one). A person who applies to a
    second posting gets a second note and no second CV: an application
    never changes the CV kept for a person already in the pool (status
    `kept` when its text differs). The first note for a posting returns
    `withdraw_code`, given once, for `POST /applications/withdraw`: it
    erases the person when the application brought them in, and takes back
    that application only otherwise.
    """
    kind = request.headers.get("content-type", "").split(";")[0].strip()
    if kind not in FILE_TYPES:
        raise HTTPException(415, f"send the file as one of {FILE_TYPES}")
    # Before the OCR model spends seconds on a page: a nonsense origin or an
    # application that does not say who applies.
    check_origin(source, posting_id, consent, services, known)
    data = await read_limited(request)
    with services.measures.activity.hold():
        (outcome,) = await run_in_threadpool(services.read_files, [data])
    if isinstance(outcome.error, ocr.OcrError) and not isinstance(
        outcome.error, ocr.NoTextError
    ):
        raise HTTPException(503, str(outcome.error))
    if outcome.error is not None or outcome.result is None:
        raise HTTPException(422, str(outcome.error))
    done = await run_in_threadpool(
        add_cv_text,
        outcome.result.text,
        services,
        source,
        posting_id,
        consent,
        known,
        outcome.result.partly_read,
        outcome.result.dates_apart,
    )
    return done.model_copy(
        update={
            "pages": outcome.result.pages,
        }
    )


@router.get(
    "/cvs", response_model=list[schemas.CvSummary], tags=[CANDIDATE_DATA]
)
def list_cvs(services: ServicesDep) -> list[schemas.CvSummary]:
    """List the CVs of the pool by pseudonym, with where each came from."""
    origins = services.repository.origins()
    statuses = services.repository.identity_statuses()
    partly = services.repository.partly_read()
    apart = services.repository.dates_apart()
    waiting = services.repository.pending()
    return [
        schemas.CvSummary(
            pseudonym=pseudonym,
            characters=len(content),
            identity=statuses.get(pseudonym, "guessed"),
            partly_read=pseudonym in partly,
            dates_apart=pseudonym in apart,
            pending_cv=pseudonym in waiting,
            origins=[
                schemas.OriginOut(**asdict(origin))
                for origin in origins.get(pseudonym, [])
            ],
        )
        for pseudonym, content in services.repository.all_cvs().items()
    ]


@router.get(
    "/cvs/{pseudonym}",
    response_model=schemas.CvContentOut,
    tags=[CANDIDATE_DATA],
)
def read_cv(pseudonym: str, services: ServicesDep) -> schemas.CvContentOut:
    """Return the identity-free content of one CV."""
    content = services.repository.get_cv(pseudonym)
    if content is None:
        raise HTTPException(404, "no CV with this pseudonym")
    return schemas.CvContentOut(pseudonym=pseudonym, content=content)


@router.post(
    "/cvs/{pseudonym}/identity",
    response_model=schemas.IdentityOut,
    tags=[CANDIDATE_DATA],
    dependencies=[Approver],
)
def confirm_identity(
    pseudonym: str, body: schemas.IdentityIn, services: ServicesDep
) -> schemas.IdentityOut:
    """Take the identity of a candidate, typed from the CV the person has.

    The typed values are cut from the kept content, put on the identity
    record and the CV is confirmed. Nothing stored is shown for this: the
    identity is still opened only by an approved action. 404 when there is
    no such CV, 422 when a typed value is left after the cut.
    """
    content = services.repository.get_cv(pseudonym)
    if content is None:
        raise HTTPException(404, "no CV with this pseudonym")
    known = intake.Known(
        body.name.strip(),
        body.email.strip() or None,
        body.phone.strip() or None,
    )
    try:
        cleared = intake.confirm(
            pseudonym, known, content, services.identities
        )
    except intake.IdentityLeftError as error:
        raise HTTPException(422, str(error)) from error
    services.repository.replace_content(pseudonym, cleared)
    services.repository.set_identity_status(pseudonym, intake.CONFIRMED)
    return schemas.IdentityOut(pseudonym=pseudonym, identity=intake.CONFIRMED)


@router.get(
    "/cvs/{pseudonym}/pending",
    response_model=schemas.PendingCvOut,
    tags=[CANDIDATE_DATA],
    dependencies=[Approver],
)
def read_pending(
    pseudonym: str, services: ServicesDep
) -> schemas.PendingCvOut:
    """Return the newer CV an application brought, next to the kept one.

    Both are identity-free. 404 when no newer CV waits for this person.
    """
    newer = services.repository.get_pending(pseudonym)
    current = services.repository.get_cv(pseudonym)
    if newer is None or current is None:
        raise HTTPException(404, "no newer CV waits for this pseudonym")
    return schemas.PendingCvOut(
        pseudonym=pseudonym,
        content=current,
        newer=newer.content,
        posting_id=newer.posting_id,
        received_at=newer.received_at,
    )


@router.post(
    "/cvs/{pseudonym}/pending",
    response_model=schemas.PendingDecisionOut,
    tags=[CANDIDATE_DATA],
    dependencies=[Approver],
)
def decide_pending(
    pseudonym: str, body: schemas.PendingDecisionIn, services: ServicesDep
) -> schemas.PendingDecisionOut:
    """Take the newer CV in place of the kept one, or turn it down.

    Taken, it replaces the kept text with the identity status and the
    marks its reading found, and the judgements of the old text go
    (judged again when asked for); turned down, it is forgotten. Either
    way it waits no more. 404 when no newer CV waits for this person.
    """
    repository = services.repository
    newer = repository.get_pending(pseudonym)
    if newer is None or repository.get_cv(pseudonym) is None:
        raise HTTPException(404, "no newer CV waits for this pseudonym")
    if body.take:
        repository.add_cv(pseudonym, newer.content)
        repository.set_identity_status(pseudonym, newer.identity)
        repository.set_partly_read(pseudonym, newer.partly_read)
        repository.set_dates_apart(pseudonym, newer.dates_apart)
    repository.drop_pending(pseudonym)
    return schemas.PendingDecisionOut(pseudonym=pseudonym, taken=body.take)


@router.delete(
    "/cvs/{pseudonym}",
    response_model=schemas.ErasureOut,
    tags=[CANDIDATE_DATA],
    dependencies=[Approver],
)
def erase_cv(
    pseudonym: str,
    services: ServicesDep,
    erased_by: str,
    identity: bool = True,
) -> schemas.ErasureOut:
    """Erase a candidate: the CV, its judgements and (by default) the identity.

    The identity side goes first (the identity record, the requests that
    were not carried out, a row on the erasure table), then the CV and its
    kept judgements; a second call finishes what a failed first one left.
    The requests that were carried out and the openings stay, as the
    history of what was done; they hold no identity value. Copies in
    backups (`data/backup-*`) are not reached. With `identity=false` only
    the CV and its judgements go.
    """
    has_cv = services.repository.get_cv(pseudonym) is not None
    if not has_cv and not services.identities.has(pseudonym):
        raise HTTPException(404, "no candidate with this pseudonym")
    who = team_name(services, erased_by, "erased_by")
    try:
        done = services.approvals.erase_candidate(pseudonym, who, identity)
    except ApprovalError as error:
        raise approval_error(error) from error
    removed = services.repository.delete_cv(pseudonym)
    return schemas.ErasureOut(
        pseudonym=pseudonym,
        cv_removed=removed,
        identity_removed=done.identity_removed,
        requests_closed=done.requests_closed,
    )


@router.post(
    "/applications/withdraw",
    response_model=schemas.WithdrawOut,
    tags=[CANDIDATE_DATA],
)
def withdraw_application(
    body: schemas.WithdrawIn, services: ServicesDep
) -> schemas.WithdrawOut:
    """Erase a candidate who asks with the code from their application.

    The code is the credential (made by the API, 72 bits, given once with
    the first note for a posting), so this needs no token and answers an
    unknown code and a used one the same way, 404. The code of the
    application that brought the person into the pool erases the person,
    not one application: the CV, its judgements, the identity record, the
    requests not yet carried out and every note of where the CV came from;
    the erasure is recorded as made by the candidate. The code of an
    application that matched a person already there takes back that
    application only (its note), as its sender proved nothing but a name
    and an address. The reply carries no pseudonym. A failed attempt is
    counted: when `config.WITHDRAW_FAILURES` fall in
    `config.WITHDRAW_WINDOW_SECONDS` every attempt gets 429 until the
    window moves on (`limits.py`), and the refusal table says so.
    """
    window = services.withdraw_limit
    wait = window.wait()
    if wait:
        # Not written down one by one: a flood would push the approvals'
        # refusals out of the table. The one that began the block is.
        raise HTTPException(
            429,
            "too many attempts, try again later",
            headers={"Retry-After": str(wait)},
        )
    found = services.repository.withdrawal_of(body.code.strip())
    if found is None:
        services.approvals.log.refuse("withdraw", "unknown-code", None, "")
        if window.fail():
            services.approvals.log.refuse("withdraw", "blocked", None, "")
        raise HTTPException(404, "no application with this code")
    pseudonym = found.pseudonym
    if not found.whole:
        services.repository.drop_application(pseudonym, found.posting_id)
        return schemas.WithdrawOut(withdrawn=True)
    try:
        services.approvals.erase_candidate(
            pseudonym, "candidate (withdrawal)", True
        )
    except ApprovalError as error:
        raise approval_error(error) from error
    services.repository.delete_cv(pseudonym)
    return schemas.WithdrawOut(withdrawn=True)


class KeptJudge:
    """A judge that only reads the judgements already kept."""

    def __init__(self, kept: dict[str, requirement_match.CvResult]) -> None:
        """Keep the judgements, by hash of the CV."""
        self.kept = kept

    def __call__(
        self, requirements: list[Requirement], cv: str
    ) -> requirement_match.CvResult:
        """Return the kept judgements of a CV; the model is never asked."""
        return self.kept[hash_of(cv)]


# How many of the best candidates the waiting screen shows.
BEST_SHOWN = 3


@router.get(
    "/postings/{posting_id}/progress",
    response_model=schemas.ProgressOut,
    tags=[CANDIDATE_DATA],
)
def read_progress(
    posting_id: str,
    services: ServicesDep,
    applicants_only: bool = False,
) -> schemas.ProgressOut:
    """Say how far the judging goes and who is best so far.

    The interface asks this while a ranking request is still running; the
    model is not asked. A CV counts when its judgements are kept, so a
    pool judged earlier is complete at once. The best candidates are
    ranked among the judged CVs only (pseudonyms, scores and counts, never
    an identity).
    """
    stored = stored_posting(posting_id, services)
    kept = services.repository.kept_judgements(posting_id)
    cvs = pool_for(posting_id, services, applicants_only)
    judged = [
        ranking.Candidate(pseudonym, content)
        for pseudonym, content in cvs.items()
        # The key of a kept row, as in `ranking.rank_pool`.
        if hash_of(ranking.judged_text(stored.text, content)) in kept
    ]
    requirements = list(stored.extraction.requirements)
    ranked = ranking.rank_pool(
        stored.text,
        requirements,
        judged,
        KeptJudge(kept),
        adjust=partial(person_checks, posting_id, services.repository),
    )
    best = []
    for item in ranked[:BEST_SHOWN]:
        statuses = ranking.counted_statuses(
            requirements, [j.status for j in item.judgements]
        )
        best.append(
            schemas.BestSoFar(
                pseudonym=item.pseudonym,
                score=item.score,
                met=statuses.count("met"),
                total=len(statuses),
            )
        )
    return schemas.ProgressOut(
        posting_id=posting_id, done=len(judged), total=len(cvs), best=best
    )


@router.get(
    "/postings/{posting_id}/ranking",
    response_model=schemas.RankingOut,
    tags=[CANDIDATE_DATA],
)
def read_ranking(
    posting_id: str,
    services: ServicesDep,
    applicants_only: bool = False,
) -> schemas.RankingOut:
    """Judge the CVs of the pool against a posting and return the ranking.

    With `applicants_only=true` only the people who applied to this posting
    are judged and ranked; a CV a recruiter added is left out of that list.
    """
    _, requirements, ranked = ranked_pool(
        posting_id, services, applicants_only
    )
    applied = services.repository.applicants(posting_id)
    partly = services.repository.partly_read()
    apart = services.repository.dates_apart()
    reserves = services.repository.reserves(posting_id)
    return schemas.RankingOut(
        posting_id=posting_id,
        applicants=len(applied),
        candidates=[
            schemas.CandidateOut(
                rank=place,
                pseudonym=item.pseudonym,
                score=item.score,
                coverage=item.coverage,
                similarity=item.similarity,
                duplicate_of=item.duplicate_of,
                applied=item.pseudonym in applied,
                partly_read=item.pseudonym in partly,
                dates_apart=item.pseudonym in apart,
                reserve=reserve_out(reserves.get(item.pseudonym)),
                judgements=[
                    judgement_out(r, j)
                    for r, j in zip(requirements, item.judgements, strict=True)
                ],
            )
            for place, item in enumerate(ranked, start=1)
        ],
    )


@router.get(
    "/postings/{posting_id}/candidates/{pseudonym}/card",
    response_model=schemas.CardOut,
    tags=[CANDIDATE_DATA],
)
def read_card(
    posting_id: str,
    pseudonym: str,
    services: ServicesDep,
    applicants_only: bool = False,
) -> schemas.CardOut:
    """Return the card of one candidate: why the score is what it is.

    The rank on the card is the place in the same list the shortlist shows:
    with `applicants_only=true`, among the people who applied.
    """
    stored, requirements, ranked = ranked_pool(
        posting_id, services, applicants_only
    )
    for place, item in enumerate(ranked, start=1):
        if item.pseudonym == pseudonym:
            built = card.build_card(
                posting_id,
                stored.extraction.title,
                requirements,
                item,
                place,
                len(ranked),
            )
            judged = ranking.judged_text(
                stored.text, services.repository.cvs()[pseudonym]
            )
            marks = list_only_marks(requirements, item, judged)
            items = [
                schemas.JudgementOut(**each, list_only=mark)
                for each, mark in zip(built["items"], marks, strict=True)
            ]
            return schemas.CardOut(
                **(built | {"items": items}),
                dates_apart=pseudonym in services.repository.dates_apart(),
                pending_cv=pseudonym in services.repository.pending(),
                duplicate_of=item.duplicate_of,
                reserve=reserve_out(
                    services.repository.reserves(posting_id).get(pseudonym)
                ),
            )
    raise HTTPException(404, "no CV with this pseudonym")


@router.get(
    "/postings/{posting_id}/candidates/{pseudonym}/record",
    response_model=schemas.RecordOut,
    dependencies=[Approver],
    tags=[CANDIDATE_DATA],
)
def read_record(
    posting_id: str, pseudonym: str, services: ServicesDep
) -> schemas.RecordOut:
    """Return who judged a candidate and what people decided about it.

    The requests are this posting's and those that named no posting. No
    model is asked and no identity is opened.
    """
    stored = stored_posting(posting_id, services)
    content = services.repository.cvs().get(pseudonym)
    if content is None:
        raise HTTPException(404, "no CV with this pseudonym")
    read = ranking.judged_text(stored.text, content)
    answers = services.repository.check_history(posting_id, pseudonym, read)
    return schemas.RecordOut(
        judge=judgement_stamp.stamp(),
        checks=[
            schemas.RecordAnswerOut(
                skill=skill, choice=choice, decided_by=who, decided_at=when
            )
            for skill, choice, who, when in answers
        ],
        requests=[
            schemas.RecordRequestOut(
                **approval_out(r).model_dump(
                    include=set(schemas.RecordRequestOut.model_fields)
                )
            )
            for r in services.approvals.log.all()
            if r.pseudonym == pseudonym and r.posting_id in (None, posting_id)
        ],
    )


def list_only_marks(
    requirements: list[Requirement], item: ranking.Ranked, cv: str
) -> list[bool]:
    """Say for each judgement whether its met rests on a list alone.

    Read when the card is asked for, from the judgements as kept: the
    padding rule lowers such mets only when a CV holds many of them
    (`requirement_match.stuffed`), and an honest short CV is made of
    little else, so the card marks the rest for a person instead.
    """
    return [
        requirement_match.list_only(judgement, cv, requirement)
        for requirement, judgement in zip(
            requirements, item.judgements, strict=True
        )
    ]


def reserve_out(kept: Reserve | None) -> schemas.ReserveOut | None:
    """Return a kept reserve as the API shows it, or None."""
    return None if kept is None else schemas.ReserveOut(**asdict(kept))


@router.put(
    "/postings/{posting_id}/candidates/{pseudonym}/reserve",
    response_model=schemas.ReserveOut,
    tags=[CANDIDATE_DATA],
    dependencies=[Approver],
)
def put_reserve(
    posting_id: str,
    pseudonym: str,
    body: schemas.ReserveIn,
    services: ServicesDep,
) -> schemas.ReserveOut:
    """Set a candidate aside for a posting, with an optional note.

    A person's decision for later, not a refusal: nothing is sent and no
    score or rank changes, so it does not wait for an approval; it is taken
    back with DELETE. Putting it again replaces the person, time and note.
    """
    stored_posting(posting_id, services)
    if pseudonym not in services.repository.all_cvs():
        raise HTTPException(404, "no CV with this pseudonym")
    who = team_name(services, body.reserved_by, "reserved_by")
    try:
        note = clean_text("note", body.note, required=False)
    except ApprovalError as error:
        raise approval_error(error) from error
    kept = services.repository.add_reserve(posting_id, pseudonym, who, note)
    return schemas.ReserveOut(**asdict(kept))


@router.delete(
    "/postings/{posting_id}/candidates/{pseudonym}/reserve",
    response_model=schemas.ReserveRemovedOut,
    tags=[CANDIDATE_DATA],
    dependencies=[Approver],
)
def delete_reserve(
    posting_id: str, pseudonym: str, services: ServicesDep
) -> schemas.ReserveRemovedOut:
    """Take a candidate out of a posting's reserves; no row is kept."""
    stored_posting(posting_id, services)
    removed = services.repository.remove_reserve(posting_id, pseudonym)
    return schemas.ReserveRemovedOut(pseudonym=pseudonym, removed=removed)


@router.post(
    "/postings/{posting_id}/candidates/{pseudonym}/checks",
    response_model=schemas.YearsCheckOut,
    dependencies=[Approver],
)
def check_years(
    posting_id: str,
    pseudonym: str,
    body: schemas.YearsCheckIn,
    services: ServicesDep,
) -> schemas.YearsCheckOut:
    """Keep a person's answer about a requirement of years that waits.

    Only a requirement whose judgement carries the warning can be answered,
    and the answer may be given again: the newest counts. No model is asked.
    """
    stored = stored_posting(posting_id, services)
    content = services.repository.cvs().get(pseudonym)
    if content is None:
        raise HTTPException(404, "no CV with this pseudonym")
    read = ranking.judged_text(stored.text, content)
    kept = services.repository.get_judgement(posting_id, read)
    waits = kept is not None and any(
        j.skill == body.skill and years_check.pending(j)
        for j in kept.judgements
    )
    if not waits:
        raise HTTPException(409, "this requirement waits for no check")
    who = team_name(services, body.decided_by, "decided_by")
    services.repository.add_check(
        posting_id, pseudonym, read, body.skill, body.choice, who
    )
    return schemas.YearsCheckOut(skill=body.skill, choice=body.choice)


@router.post(
    "/postings/{posting_id}/candidates/{pseudonym}/questions",
    response_model=schemas.AnswerOut,
    tags=[CANDIDATE_DATA],
)
async def ask_question(
    posting_id: str,
    pseudonym: str,
    body: schemas.QuestionIn,
    services: ServicesDep,
) -> schemas.AnswerOut:
    """Ask the agent a question about one candidate; a claim has a quote."""
    stored_posting(posting_id, services)
    statuses = services.repository.identity_statuses()
    if statuses.get(pseudonym) == intake.UNCERTAIN:
        raise HTTPException(
            409,
            "the identity of this CV is uncertain: type it first, so the "
            "model does not read a name",
        )
    cvs = services.repository.cvs()
    try:
        with services.measures.activity.hold():
            answer = await services.asker(cvs, pseudonym, body.question)
    except qa.UnknownCandidateError as error:
        raise HTTPException(404, "no CV with this pseudonym") from error
    return schemas.AnswerOut(
        pseudonym=answer.pseudonym,
        question=answer.question,
        answer=answer.answer,
        evidence=answer.evidence,
        reason=answer.reason,
    )


@router.post(
    "/postings/{posting_id}/agent-runs",
    response_model=schemas.AgentRunOut,
    tags=[CANDIDATE_DATA],
)
async def run_agent(
    posting_id: str, services: ServicesDep
) -> schemas.AgentRunOut:
    """Let the agent rank the pool through the tools and report the run."""
    stored = stored_posting(posting_id, services)
    with services.measures.activity.hold():
        run = await services.agent_ranker(
            {posting_id: stored.text}, services.repository.cvs(), posting_id
        )
    # The order is also computed in code, and the reply says whether the
    # agent gave the same: a ranking is not taken from the agent's word.
    _, _, ranked = ranked_pool(posting_id, services)
    code_order = [item.pseudonym for item in ranked]
    return schemas.AgentRunOut(
        posting_id=posting_id,
        order=list(run.order),
        code_order=code_order,
        agrees=list(run.order) == code_order,
        strict=run.strict,
        tools=list(run.tools),
        steps=run.steps,
        seconds=run.seconds,
        failure=run.failure,
        intent=run.intent,
        verdict=run.verdict,
    )


@router.post(
    "/approvals", response_model=schemas.ApprovalOut, dependencies=[Approver]
)
def request_approval(
    body: schemas.ApprovalIn, services: ServicesDep
) -> schemas.ApprovalOut:
    """Ask to invite a candidate; a person must approve before it is sent."""
    if body.posting_id is not None and (
        services.repository.get_posting(body.posting_id) is None
    ):
        raise HTTPException(422, "no posting has this number")
    try:
        made = services.approvals.request(
            body.pseudonym,
            "invitation",
            asked_by(services, body.requested_by),
            body.reason,
            body.starts_at,
            body.minutes,
            body.location,
            body.language,
            online=wants_online(body.online),
            posting_id=body.posting_id,
        )
    except ApprovalError as error:
        raise approval_error(error) from error
    return approval_out(made)


@router.get(
    "/approvals",
    response_model=list[schemas.ApprovalOut],
    dependencies=[Approver],
)
def list_approvals(
    services: ServicesDep, status: str | None = None
) -> list[schemas.ApprovalOut]:
    """List the requests, optionally only those with one status."""
    found = services.approvals.log.all()
    return [approval_out(r) for r in found if status in (None, r.status)]


@router.get(
    "/approvals/page",
    response_model=schemas.ApprovalPageOut,
    dependencies=[Approver],
)
def page_approvals(
    services: ServicesDep,
    state: Literal["pending", "approved", "sent", "rejected", "all"]
    | None = None,
    candidate: Annotated[str, Query(max_length=40)] = "",
    old_cancels: bool = False,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=queue.MAX_PAGE)] = queue.PAGE_SIZE,
    request: Annotated[int | None, Query(ge=1)] = None,
) -> schemas.ApprovalPageOut:
    """Return one page of the approval list, filtered on the server.

    With no state the page opens on what waits for a decision, else what
    waits to be sent again, else everything. `request` returns that
    request as `linked` when the page does not hold it.
    """
    made = queue.page(
        services.approvals.log.all(),
        datetime.now(UTC).timestamp(),
        state=state,
        candidate=candidate,
        old_cancels=old_cancels,
        offset=offset,
        limit=limit,
        request_id=request,
    )
    return schemas.ApprovalPageOut(
        state=made.state,
        items=[approval_out(r) for _, r in made.entries],
        related=[approval_out(r) for r in made.related],
        linked=approval_out(made.linked) if made.linked else None,
        counts=schemas.ApprovalCountsOut(**made.counts),
        groups=schemas.ApprovalCountsOut(**made.groups),
        total=made.total,
        hidden=made.hidden,
        hidden_days=queue.KEEP_CANCELLED_DAYS,
        next_offset=made.next_offset,
    )


@router.get(
    "/approvals/interviews",
    response_model=list[schemas.InterviewOut],
    dependencies=[Approver],
)
def list_interviews(services: ServicesDep) -> list[schemas.InterviewOut]:
    """List the sent invitations as interviews, soonest meeting first."""
    found = services.approvals.interviews()
    titles = {
        i.posting_id: posting_title(services, i.posting_id) for i in found
    }
    return [interview_out(i, titles[i.posting_id]) for i in found]


@router.get(
    "/approvals/interviews/names",
    response_model=list[schemas.ShownNameOut],
    dependencies=[Approver],
)
def list_interview_names(
    services: ServicesDep, shown_to: str
) -> list[schemas.ShownNameOut]:
    """Give the names of the candidates of the scheduled interviews.

    For the screen of the interviews only: the team meets these people by
    name. `shown_to` is the person of the team list who looks (409 with an
    empty list, 422 for a name off it); each name given is written down
    with that person and the invitation it rests on. Only a sent invitation
    that was not cancelled gives a name, and only the name.
    """
    person = team_name(services, shown_to, "shown_to")
    try:
        shown = services.approvals.shown_names(person)
    except ApprovalError as error:
        raise approval_error(error) from error
    return [
        schemas.ShownNameOut(
            interview_id=each.interview_id,
            pseudonym=each.pseudonym,
            name=each.name,
        )
        for each in shown
    ]


# What a candidate reads when a short link does not open the room. Turkish
# and English together, since nothing is known about the reader; none of
# them says which interview it was or when it is.
JOIN_REFUSED = {
    404: "Bu bağlantı geçerli değil. / This link is not valid.",
    410: (
        "Bu bağlantı artık geçerli değil: görüşme iptal edildi, değişti ya "
        "da bitti. Son e-postadaki bağlantıyı kullanın. / This link does "
        "not work any more: the interview was cancelled, changed or is "
        "over. Please use the link of the latest e-mail."
    ),
    425: (
        "Görüşme odası henüz açılmadı; görüşmeye yakın bir zamanda "
        "yeniden deneyin. / The room is not open yet; please try again "
        "closer to the interview."
    ),
}


@router.get("/j/{code}", include_in_schema=False)
def read_join(code: str, services: ServicesDep) -> Response:
    """Send a candidate to the room of an interview from a short code.

    Open to everyone who holds the code: the signature in it cannot be
    guessed, it opens only while the interview's room is open, and the
    token is made here, when it is opened, and kept out of every e-mail.
    The reply is never cached and carries no referrer.
    """
    headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
    try:
        link = services.approvals.join_link(code)
    except NotFoundError:
        status = 404
    except LinkNotYetError:
        status = 425
    except LinkGoneError:
        status = 410
    else:
        return RedirectResponse(link, status_code=302, headers=headers)
    return Response(
        JOIN_REFUSED[status],
        status_code=status,
        media_type="text/plain; charset=utf-8",
        headers=headers,
    )


@router.get(
    "/approvals/interviews/{interview_id}/host-link",
    response_model=schemas.HostLinkOut,
    dependencies=[Approver],
)
def read_host_link(
    interview_id: int, response: Response, services: ServicesDep
) -> schemas.HostLinkOut:
    """Give the host the link of an interview's room, with a moderator token.

    The link is a credential: it is made when asked for, kept out of every
    list, and not cached.
    """
    try:
        made = services.approvals.host_link(interview_id)
    except ApprovalError as error:
        raise approval_error(error) from error
    response.headers["Cache-Control"] = "no-store"
    return schemas.HostLinkOut(
        url=made.url,
        opens_at=made.opens_at.isoformat(),
        closes_at=made.closes_at.isoformat(),
    )


@router.post(
    "/approvals/interviews/{interview_id}/reschedule",
    response_model=schemas.ApprovalOut,
    dependencies=[Approver],
)
def request_reschedule(
    interview_id: int, body: schemas.ChangeIn, services: ServicesDep
) -> schemas.ApprovalOut:
    """Ask to move a sent invitation; nothing is sent until it is approved."""
    try:
        made = services.approvals.request_change(
            interview_id,
            "reschedule",
            asked_by(services, body.requested_by),
            body.starts_at,
            body.minutes,
            body.location,
            online=wants_online(body.online),
        )
    except ApprovalError as error:
        raise approval_error(error) from error
    return approval_out(made)


@router.post(
    "/approvals/interviews/{interview_id}/cancel",
    response_model=schemas.ApprovalOut,
    dependencies=[Approver],
)
def request_cancel(
    interview_id: int, body: schemas.CancelIn, services: ServicesDep
) -> schemas.ApprovalOut:
    """Ask to cancel a sent invitation; nothing is sent before approval."""
    try:
        made = services.approvals.request_change(
            interview_id, "cancel", asked_by(services, body.requested_by)
        )
    except ApprovalError as error:
        raise approval_error(error) from error
    return approval_out(made)


@router.get(
    "/team", response_model=list[schemas.MemberOut], dependencies=[Approver]
)
def list_team(services: ServicesDep) -> list[schemas.MemberOut]:
    """List the hiring team: the names a decision or an erasure may carry."""
    return [member_out(m) for m in services.repository.team()]


@router.post(
    "/team", response_model=schemas.MemberOut, dependencies=[Approver]
)
def add_member(
    body: schemas.MemberIn, services: ServicesDep
) -> schemas.MemberOut:
    """Add a person to the team; 409 when the team has the name."""
    name, role = member_text(body)
    try:
        return member_out(services.repository.add_member(name, role))
    except TeamError as error:
        raise HTTPException(409, str(error)) from error


@router.put(
    "/team/{member_id}",
    response_model=schemas.MemberOut,
    dependencies=[Approver],
)
def change_member(
    member_id: int, body: schemas.MemberIn, services: ServicesDep
) -> schemas.MemberOut:
    """Change a person's name or role; the records keep the old name."""
    name, role = member_text(body)
    if all(m.id != member_id for m in services.repository.team()):
        raise HTTPException(404, "no such person on the team")
    try:
        changed = services.repository.change_member(member_id, name, role)
    except TeamError as error:
        raise HTTPException(409, str(error)) from error
    return member_out(changed)


@router.delete(
    "/team/{member_id}",
    response_model=schemas.MemberRemovedOut,
    dependencies=[Approver],
)
def remove_member(
    member_id: int, services: ServicesDep
) -> schemas.MemberRemovedOut:
    """Take a person off the team; what they did stays in the records."""
    if not services.repository.remove_member(member_id):
        raise HTTPException(404, "no such person on the team")
    return schemas.MemberRemovedOut(id=member_id, removed=True)


@router.get(
    "/approvals/audit",
    response_model=schemas.AuditOut,
    dependencies=[Approver],
)
def audit_approvals(services: ServicesDep) -> schemas.AuditOut:
    """Check the approval records: is every opening backed by an approval?"""
    report = audit.audit(services.identities)
    return schemas.AuditOut(
        requests=report.requests,
        carried_out=report.carried_out,
        openings=report.openings,
        violations=len(report.violations),
        warnings=len(report.findings) - len(report.violations),
        unapproved=report.unapproved,
        refused=report.refusals,
        erasures=report.erasures,
        showings=report.showings,
        findings=[
            schemas.FindingOut(
                severity=f.severity,
                code=f.code,
                request_id=f.request_id,
                pseudonym=f.pseudonym,
                detail=f.text,
            )
            for f in report.findings
        ],
    )


@router.get(
    "/approvals/{request_id}/preview",
    response_model=schemas.PreviewOut,
    dependencies=[Approver],
)
def preview_approval(
    request_id: int, services: ServicesDep
) -> schemas.PreviewOut:
    """Show the invitation of a request without opening any identity."""
    try:
        request = services.approvals.get(request_id)
    except ApprovalError as error:
        raise approval_error(error) from error
    shown = invitation.build_preview(request)
    return schemas.PreviewOut(
        subject=shown.subject, body=shown.body, attachment=shown.attachment
    )


@router.get(
    "/approvals/{request_id}",
    response_model=schemas.ApprovalOut,
    dependencies=[Approver],
)
def read_approval(
    request_id: int, services: ServicesDep
) -> schemas.ApprovalOut:
    """Return one request."""
    try:
        return approval_out(services.approvals.get(request_id))
    except ApprovalError as error:
        raise approval_error(error) from error


@router.post(
    "/approvals/{request_id}/decision",
    response_model=schemas.ApprovalOut,
    dependencies=[Approver],
)
def decide_approval(
    request_id: int, body: schemas.DecisionIn, services: ServicesDep
) -> schemas.ApprovalOut:
    """Approve or reject a request, in the name of a person."""
    try:
        decided = services.approvals.decide(
            request_id,
            team_name(services, body.approver, "approver"),
            body.approve,
            body.note,
        )
    except ApprovalError as error:
        raise approval_error(error) from error
    return approval_out(decided)


@router.post(
    "/approvals/{request_id}/send",
    response_model=schemas.ApprovalOut,
    dependencies=[Approver],
)
def send_approved(
    request_id: int, services: ServicesDep
) -> schemas.ApprovalOut:
    """Send the e-mail of an approved request (invitation or change), once."""
    try:
        done = invitation.send_invitation(
            services.approvals, request_id, services.deliver
        )
    except invitation.NoAddressError as error:
        raise HTTPException(422, str(error)) from error
    except invitation.InvitationError as error:
        raise HTTPException(502, str(error)) from error
    except ApprovalError as error:
        raise approval_error(error) from error
    return approval_out(done)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Close what the app opened when it stops."""
    yield
    tracing.flush()
    app.state.services.close()


async def screen_replies(request: Request, call_next):
    """Refuse a reply about candidates that carries a name not allowed.

    Only the routes tagged CANDIDATE_DATA are looked at, and only the keys
    of the JSON, never the values. A refused reply becomes a 500 that names
    the keys, so a field added by mistake (a name, an e-mail) fails loudly
    in tests and never reaches the screen.
    """
    response = await call_next(request)
    route = request.scope.get("route")
    if route is None or CANDIDATE_DATA not in getattr(route, "tags", []):
        return response
    # An error body is only {"detail": "..."}, written by this API.
    if response.status_code >= 400:
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    try:
        profile.active().screen("output", json.loads(body or b"null"))
    except FieldNotAllowedError as error:
        return JSONResponse({"detail": str(error)}, status_code=500)
    headers = {
        k: v
        for k, v in response.headers.items()
        if k.lower() != "content-length"
    }
    return Response(
        body,
        status_code=response.status_code,
        headers=headers,
        media_type=response.media_type,
    )


def create_app(
    identities: intake.Store,
    extractor: Extractor = job_posting.extract,
    judge: Judge | None = None,
    repository: Repository | None = None,
    token: str | None = None,
    allowed_hosts: tuple[str, ...] = config.API_ALLOWED_HOSTS,
    allowed_origins: tuple[str, ...] = config.API_ALLOWED_ORIGINS,
    **services: object,
) -> FastAPI:
    """Make the app with the given services (stand-ins in tests).

    Args:
        identities: The open identity store.
        extractor: Extracts the requirements of a posting.
        judge: Judges requirements against a CV; the model with the
            judgement critic when not given (it removes the
            answers without a quote at a cost of about half a second a CV).
        repository: Where postings, CVs and judgements are kept.
        token: The API token of the approval endpoints; None turns them off.
        allowed_hosts: The Host names the API answers to.
        allowed_origins: The browser origins that may read its answers.
        services: Stand-ins for `asker`, `agent_ranker`, `deliver` and
            `probes`.
    """
    # A profile that is missing or broken stops the app here, not at the
    # first reply.
    profile.active()
    app = FastAPI(title="CiteHire", lifespan=lifespan)
    app.state.services = Services(
        identities,
        repository or Repository(),
        extractor,
        judge or partial(requirement_match.judge_each, review=True),
        ApprovalService(identities),
        token=token,
        **services,
    )
    app.state.services.approvals.hold = partial(
        waiting_checks, app.state.services.repository
    )
    app.middleware("http")(screen_replies)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins),
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", *IDENTITY_HEADERS],
    )
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=list(allowed_hosts)
    )
    app.include_router(router)
    if config.text_cvs_enabled():
        app.include_router(text_router)
    return app


def create_default_app() -> FastAPI:
    """Make the app with the real stores, the local model and the mail.

    Raises:
        config.ConfigError: If the identity passphrase is not set or the
            API token set in the environment is too short.
    """
    # Only the real app traces; a test app made by create_app never does.
    tracing.enable()
    identities = intake.open_default_store()
    repository = Repository(config.WORK_DB_PATH, config.identity_db_key())
    # A token set in the environment wins; otherwise the API keeps one of
    # its own, so the approvals are never off for want of a command.
    token = config.api_token() or own_token.read_or_make(config.API_TOKEN_FILE)
    app = create_app(
        identities,
        repository=repository,
        token=token,
        # Only the real app can send a posting out, and only once a person
        # turned that on (off in a new installation).
        cloud=cloud_reading.CloudReading(
            cloud_reading.Settings(config.CLOUD_READING_PATH),
            audit_path=config.CLOUD_AUDIT_PATH,
        ),
        tagger=tagger_setup.Tagger(),
    )
    # A tagger that is on starts with the application.
    app.state.services.tagger.resume()
    app.state.services.owned = [identities, repository]
    # The official days of the chosen country are written at every start and
    # are locked; the days a person adds stay beside them.
    app.state.services.approvals.sync_holidays()
    return app
