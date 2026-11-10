"""The FastAPI application: three endpoints and the state they share.

- `POST /postings`: take a posting text, extract its requirements with
  the local model and return them (with the requirements left out as
  protected and the items the checks dropped), so the user can check them;
- `POST /cvs`: take a CV text, separate its identity into the encrypted
  store and keep the rest under a pseudonym; the answer holds the
  pseudonym only;
- `GET /postings/{id}/ranking`: judge every uploaded CV against the
  requirements of the posting and return them ranked, each with its score
  and, per requirement, the status and the quote of the CV that shows it.

The handlers are plain module-level functions that read their services
from `app.state`, so the app can be built with stand-ins in tests
(`create_app`) and with the real model and the real identity store when
run (`create_default_app`). Identity is handled through `src/identity`
only. The server is meant to listen on 127.0.0.1.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request

from src.api import schemas
from src.api.repository import Repository
from src.identity import intake
from src.knowledge import job_posting, ollama, ranking, requirement_match
from src.knowledge.job_posting import Requirement

Extractor = Callable[[str], job_posting.Extraction]
Judge = Callable[[list[Requirement], str], requirement_match.CvResult]


@dataclass
class Services:
    """What the handlers need, set once when the app is made."""

    identities: intake.Store
    repository: Repository
    extractor: Extractor
    judge: Judge
    owns_identities: bool = False

    def close(self) -> None:
        """Close the identity store if this app opened it."""
        if self.owns_identities:
            self.identities.close()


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
        """Return the judgements of a CV, from memory when they exist."""
        memory = self.services.repository.judgements
        key = (self.posting_id, cv)
        if key not in memory:
            memory[key] = self.services.judge(requirements, cv)
        return memory[key]


router = APIRouter()


def get_services(request: Request) -> Services:
    """Return the services of the running app."""
    return request.app.state.services


ServicesDep = Annotated[Services, Depends(get_services)]


def model_error(error: ollama.OllamaError) -> HTTPException:
    """Turn a model server problem into an HTTP error."""
    if isinstance(error, ollama.PromptTooLongError):
        return HTTPException(413, str(error))
    if isinstance(error, ollama.TruncatedPromptError):
        return HTTPException(502, str(error))
    return HTTPException(503, str(error))


@router.post("/postings", response_model=schemas.PostingOut)
def upload_posting(
    body: schemas.TextIn, services: ServicesDep
) -> schemas.PostingOut:
    """Extract the requirements of a posting and keep the posting."""
    try:
        extraction = services.extractor(body.text)
    except ollama.OllamaError as error:
        raise model_error(error) from error
    except job_posting.ExtractionError as error:
        raise HTTPException(502, str(error)) from error
    posting_id = services.repository.add_posting(body.text, extraction)
    return schemas.PostingOut(
        posting_id=posting_id,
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


@router.post("/cvs", response_model=schemas.CvOut)
def upload_cv(body: schemas.TextIn, services: ServicesDep) -> schemas.CvOut:
    """Separate a CV's identity, keep the rest and return the pseudonym."""
    taken = intake.take_in(body.text, services.identities)
    services.repository.add_cv(taken.pseudonym, taken.content)
    return schemas.CvOut(pseudonym=taken.pseudonym)


@router.get(
    "/postings/{posting_id}/ranking", response_model=schemas.RankingOut
)
def read_ranking(posting_id: str, services: ServicesDep) -> schemas.RankingOut:
    """Judge every uploaded CV against a posting and return the ranking."""
    stored = services.repository.postings.get(posting_id)
    if stored is None:
        raise HTTPException(404, "no posting with this id")
    requirements = list(stored.extraction.requirements)
    candidates = [
        ranking.Candidate(pseudonym, content)
        for pseudonym, content in services.repository.cvs.items()
    ]
    try:
        ranked = ranking.rank_pool(
            stored.text,
            requirements,
            candidates,
            PostingJudge(posting_id, services),
        )
    except ollama.OllamaError as error:
        raise model_error(error) from error
    return schemas.RankingOut(
        posting_id=posting_id,
        candidates=[
            schemas.CandidateOut(
                rank=place,
                pseudonym=item.pseudonym,
                score=item.score,
                coverage=item.coverage,
                similarity=item.similarity,
                judgements=[
                    schemas.JudgementOut(
                        skill=j.skill,
                        importance=r.importance,
                        status=j.status,
                        quote=j.quote,
                        note=j.note,
                    )
                    for r, j in zip(requirements, item.judgements, strict=True)
                ],
            )
            for place, item in enumerate(ranked, start=1)
        ],
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Close what the app opened when it stops."""
    yield
    app.state.services.close()


def create_app(
    identities: intake.Store,
    extractor: Extractor = job_posting.extract,
    judge: Judge = requirement_match.judge_each,
    repository: Repository | None = None,
) -> FastAPI:
    """Make the app with the given services (stand-ins in tests)."""
    app = FastAPI(title="CiteHire", lifespan=lifespan)
    app.state.services = Services(
        identities, repository or Repository(), extractor, judge
    )
    app.include_router(router)
    return app


def create_default_app() -> FastAPI:
    """Make the app with the real identity store and the local model.

    Raises:
        config.ConfigError: If the identity passphrase is not set.
    """
    app = create_app(intake.open_default_store())
    app.state.services.owns_identities = True
    return app
