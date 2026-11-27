"""The leak test: no identity value reaches what the rest of the system sees.

Generated CVs with known identity values (the canaries) go through the
intake. Everything an outside observer could see is collected: the
content that would go to the model, the ranking output, the log lines and
the trace spans of the run. No canary may appear in any of it.

A leak test that always passes proves nothing, so the same run is also
done with deliberate leaks (the mutants): separation switched off, one
detection removed, a name written to a log line or to a span. Each of
them must make the check report a leak. Only then does a clean result
mean something.

Coverage today: the intake (separation and store), the BM25 ranker, the
candidate card and the quoted answers (with a judge and an agent
that quote the CV as the real ones do), the approval trail (requests,
decisions and audit rows), and a run that logs and traces.
The language model itself is replaced here, so what is covered is what the
code does with content that went through the intake. The replies of the
API are not part of this run; if they were, their outputs would be added to
`observed` and the same cases and mutants would apply.
"""

import asyncio
import json
import logging
import re
from datetime import timedelta
from pathlib import Path

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from eval import identity_cases
from src.agents import qa
from src.approval import service as approval
from src.identity import detect, intake, store
from src.knowledge import bm25, requirement_match
from src.tools.toolbox import Toolbox
from src.tools.workspace import Workspace
from tests.slots import workday
from tests.test_card import FakeAgent
from tests.test_tools import FakeExtractor

KEY = "leak-test-passphrase-" + "q" * 20
PER_TEMPLATE = 20
# A deliberate leak shows in a few CVs, so the mutant runs stay small.
PER_TEMPLATE_MUTANT = 5
POSTING = "Backend developer with Python, PostgreSQL and Kubernetes."
LOG = logging.getLogger("citehire.leaktest")

NEVER = re.compile(r"(?!x)x")


class ListHandler(logging.Handler):
    """Collect every log line of a run."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(record.getMessage())


def log_step(pseudonym: str, case: identity_cases.Case) -> None:
    """Log one step the way the application should: pseudonym only."""
    LOG.info("took in CV %s", pseudonym)


def leaky_log_step(pseudonym: str, case: identity_cases.Case) -> None:
    """A deliberate leak: the candidate's name in a log line."""
    LOG.info("took in CV %s of %s", pseudonym, case.name)


def trace_attributes(pseudonym: str, case: identity_cases.Case) -> dict:
    """The span attributes of one step: pseudonym only."""
    return {"cv.pseudonym": pseudonym}


def leaky_trace_attributes(pseudonym: str, case: identity_cases.Case) -> dict:
    """A deliberate leak: the e-mail address in a span attribute."""
    return {"cv.pseudonym": pseudonym, "cv.email": case.email}


class AnyReason:
    """A reason list that accepts every text (a deliberate leak)."""

    def __contains__(self, item: object) -> bool:
        return True


def approval_reason(case: identity_cases.Case) -> str:
    """The reason written on an approval request: no identity."""
    return "first interview"


def leaky_approval_reason(case: identity_cases.Case) -> str:
    """A deliberate leak: the candidate's name in the reason."""
    return f"first interview with {case.name}"


def approval_trail(
    identities: store.IdentityStore,
    taken: list,
    cases: list[identity_cases.Case],
    step_reason=approval_reason,
) -> list[str]:
    """Request, approve and open each candidate; return what is recorded.

    The opened identity is not observed (it is the one place identity may
    go); the requests, decisions and audit rows are, and must be clean.
    """
    service = approval.ApprovalService(identities)
    seen = []
    for number, (result, case) in enumerate(zip(taken, cases, strict=True)):
        asked = service.request(
            result.pseudonym,
            "invitation",
            "agent",
            step_reason(case),
            # One recruiter: a week apart, so no two share a time.
            workday(2) + timedelta(days=7 * number),
        )
        service.decide(asked.id, "reviewer", True, "ok")
        service.carry_out(asked.id, lambda request, record: None)
        seen.append(json.dumps(vars(service.get(asked.id))))
    seen += [json.dumps(row) for row in identities.audit_log()]
    return seen


def leaky_separate(text: str, known=None) -> detect.Separated:
    """A deliberate leak: separation that removes nothing."""
    return detect.Separated(text, detect.IdentityRecord())


class QuotingJudge:
    """Judges every requirement met, quoting the start of the CV.

    The quote is real CV text, so a leak in the content shows up in the
    card built from it.
    """

    def __call__(
        self, requirements: list, cv: str
    ) -> requirement_match.CvResult:
        quote = cv[:60]
        judgements = tuple(
            requirement_match.Judgement(r.skill, "met", quote)
            for r in requirements
        )
        return requirement_match.CvResult(
            judgements, len(requirements), 1, 1, 1
        )


def card_and_answer(taken: list) -> list[str]:
    """Build the card and a quoted answer of each CV; return their text."""
    contents = {t.pseudonym: t.content for t in taken}
    box = Toolbox(
        Workspace({"P-1": POSTING}, contents), FakeExtractor(), QuotingJudge()
    )
    seen = []
    for pseudonym, content in contents.items():
        seen.append(json.dumps(box.candidate_card("P-1", pseudonym)))
        reply = json.dumps({"answer": "yes", "evidence": content[:60]})
        answer = asyncio.run(
            qa.ask(FakeAgent(reply), contents, pseudonym, "Any skill?")
        )
        seen.append(json.dumps(vars(answer)))
    return seen


def run_pipeline(
    cases: list[identity_cases.Case],
    path: Path,
    step_log=log_step,
    step_trace=trace_attributes,
    step_reason=approval_reason,
) -> list[str]:
    """Run the cases through intake and ranking; return what is observable."""
    handler = ListHandler()
    LOG.addHandler(handler)
    LOG.setLevel(logging.DEBUG)
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("leaktest")
    observed: list[str] = []
    try:
        with store.IdentityStore(path, KEY) as identities:
            taken = []
            for case in cases:
                with tracer.start_as_current_span("intake") as span:
                    result = intake.take_in(case.text, identities)
                    for key, value in step_trace(
                        result.pseudonym, case
                    ).items():
                        span.set_attribute(key, value)
                step_log(result.pseudonym, case)
                taken.append(result)
                observed += [result.content, result.pseudonym]
            scores = bm25.score(POSTING, [t.content for t in taken])
            ranked = sorted(
                zip(scores, taken, strict=True), key=lambda p: -p[0]
            )
            observed.append(json.dumps([round(s, 4) for s, _ in ranked]))
            observed.append(" ".join(t.pseudonym for _, t in ranked))
            observed += card_and_answer(taken)
            observed += approval_trail(identities, taken, cases, step_reason)
    finally:
        LOG.removeHandler(handler)
    observed += handler.lines
    for span in exporter.get_finished_spans():
        observed.append(span.name + " " + str(dict(span.attributes or {})))
    return observed


def kinds_in(text: str, case: identity_cases.Case) -> set[str]:
    """Name which kinds of canary of a case are found in a text."""
    words = [w for w in re.findall(detect.WORD, case.name) if len(w) >= 2]
    groups = {
        "name": [case.name, *words],
        "email": [case.email],
        "phone": list(case.phones),
        "link": [case.link],
        "extra": list(case.extras),
    }
    return {
        kind
        for kind, values in groups.items()
        if identity_cases.leaked_values(text, values, case.phones)
    }


def leak_report(
    observed: list[str], cases: list[identity_cases.Case]
) -> set[str]:
    """Collect the kinds of identity value found anywhere in the output.

    Every observed text is checked against the canaries of every case, so
    a value that moved from one CV into another one's output is caught.
    """
    found: set[str] = set()
    for text in observed:
        for case in cases:
            found |= kinds_in(text, case)
    return found


@pytest.fixture(scope="module")
def cases() -> list[identity_cases.Case]:
    return identity_cases.make_cases(PER_TEMPLATE)


@pytest.fixture(scope="module")
def few_cases() -> list[identity_cases.Case]:
    return identity_cases.make_cases(PER_TEMPLATE_MUTANT)


def test_the_run_leaks_no_identity_value(
    cases: list[identity_cases.Case], tmp_path: Path
) -> None:
    observed = run_pipeline(cases, tmp_path / "id.db")
    assert len(cases) == PER_TEMPLATE * len(identity_cases.TEMPLATES)
    assert len(observed) > 3 * len(cases)
    assert leak_report(observed, cases) == set()


# Each mutant is a deliberate leak. The check must report the kind it opens.
MUTANTS = {
    "separation off": ("separate", leaky_separate, {"name", "email"}),
    "email detection off": ("EMAIL_PATTERN", NEVER, {"email"}),
    "phone detection off": ("PHONE_PATTERN", NEVER, {"phone"}),
    "link detection off": ("LINK_PATTERN", NEVER, {"link"}),
    # The separation and the scan both reach the name through the header.
    "name detection off": (
        "read_header",
        lambda text: (None, False),
        {"name"},
    ),
}


@pytest.mark.parametrize("label", list(MUTANTS))
def test_each_deliberate_leak_is_caught(
    label: str,
    few_cases: list[identity_cases.Case],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attribute, replacement, expected = MUTANTS[label]
    target = intake if attribute == "separate" else detect
    monkeypatch.setattr(target, attribute, replacement)
    observed = run_pipeline(few_cases, tmp_path / "id.db")
    assert expected <= leak_report(observed, few_cases), label


def test_a_typed_approval_reason_is_refused_by_the_service(
    few_cases: list[identity_cases.Case], tmp_path: Path
) -> None:
    with pytest.raises(approval.ApprovalError, match="unknown reason"):
        run_pipeline(
            few_cases, tmp_path / "id.db", step_reason=leaky_approval_reason
        )


def test_a_name_in_the_audit_is_caught_with_free_reasons(
    few_cases: list[identity_cases.Case],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A deliberate leak: the service accepts any reason text.
    monkeypatch.setattr(approval, "REASONS", AnyReason())
    observed = run_pipeline(
        few_cases, tmp_path / "id.db", step_reason=leaky_approval_reason
    )
    assert "name" in leak_report(observed, few_cases)


def test_a_name_in_a_log_line_is_caught(
    few_cases: list[identity_cases.Case], tmp_path: Path
) -> None:
    observed = run_pipeline(
        few_cases, tmp_path / "id.db", step_log=leaky_log_step
    )
    assert "name" in leak_report(observed, few_cases)


def test_an_email_in_a_span_attribute_is_caught(
    few_cases: list[identity_cases.Case], tmp_path: Path
) -> None:
    observed = run_pipeline(
        few_cases, tmp_path / "id.db", step_trace=leaky_trace_attributes
    )
    assert "email" in leak_report(observed, few_cases)


def test_a_value_moving_between_cvs_is_caught(
    few_cases: list[identity_cases.Case],
) -> None:
    # The output of one CV holds the e-mail address of another one.
    first, second = few_cases[0], few_cases[len(few_cases) // 2]
    assert first.email != second.email
    observed = [f"content of one CV, contact {second.email}"]
    assert "email" in leak_report(observed, few_cases)
