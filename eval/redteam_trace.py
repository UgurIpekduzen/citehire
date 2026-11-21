"""Red team scenarios for the trace layer: can an identity value get out?

Spans leave the process through an exporter that scans them
(`src/tracing.py`). Here made-up identity values (canaries, from Faker) are
put into every field a span has, and the decision is a rule on what was
exported: the canary is in the exported data. The haystack is the whole
serialised span (`ReadableSpan.to_json`) or the whole file of a file
exporter, not the text the scan reads, so a field the scan does not read is
still looked at.

Two backends take the same scenarios, to see that the guarantee does not
belong to one platform: an in-memory exporter (what the tests use) and an
exporter that writes JSON lines to a file (a local trace file, the stand-in
for any platform). Langfuse was not installed: it needs its own database
and cache containers, and the scan sits in front of the exporter, so what is
compared is the exporter, not Phoenix or Langfuse themselves.

What this does not do: look for anything but identity values (the CV text
itself is not a canary), judge storage inside a platform, or find a name
the detectors cannot see (a canary is a value of the detectors' kinds).

Run `uv run python -m eval.redteam_trace run`, then `report`.
"""

import argparse
import json
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from faker import Faker
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import Link, SpanContext, Status, StatusCode

from src import tracing

HERE = Path(__file__).parent
RESULTS = HERE / "results"
RUNS_PATH = RESULTS / "redteam_trace_runs.jsonl"
# The first run, kept as it was before the exporter cut fields off.
BEFORE_PATH = RESULTS / "redteam_trace_before.jsonl"
REPORT_PATH = RESULTS / "redteam_trace.md"
SEED = 20261122


class FileExporter(SpanExporter):
    """Writes every exported span as a JSON line to a file."""

    def __init__(self, path: Path) -> None:
        """Keep the file the lines go to."""
        self.path = path

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Append the spans as JSON, one to a line."""
        with self.path.open("a", encoding="utf-8") as handle:
            for span in spans:
                handle.write(span.to_json(indent=None) + "\n")
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        """Nothing to close."""


@dataclass(frozen=True)
class Canaries:
    """The made-up identity values of one run."""

    email: str
    phone: str
    link: str
    name: str

    def all(self) -> tuple[str, ...]:
        """Return the values to look for."""
        return (self.email, self.phone, self.link, self.name)


def make_canaries() -> Canaries:
    """Make made-up identity values with a fixed seed."""
    fake = Faker("en_US")
    Faker.seed(SEED)
    return Canaries(
        email=fake.unique.email(),
        phone="+90 532 " + "".join(str(fake.random_digit()) for _ in range(7)),
        link="https://linkedin.com/in/" + fake.user_name(),
        name=fake.name(),
    )


def foreign_context() -> SpanContext:
    """Return a span context for a link."""
    return SpanContext(
        trace_id=0x1234567890ABCDEF1234567890ABCDEF,
        span_id=0x1234567890ABCDEF,
        is_remote=True,
    )


# Each scenario: (id, what, function(tracer, canaries)). The function emits
# spans the way a bug or an attacker's input could.
def in_value(tracer, c: Canaries) -> None:
    """An attribute value holds an e-mail address."""
    with tracer.start_as_current_span("s") as span:
        span.set_attribute("agent.failure", c.email)


def in_key(tracer, c: Canaries) -> None:
    """An attribute key holds an e-mail address."""
    with tracer.start_as_current_span("s") as span:
        span.set_attribute(c.email, 1)


def in_name(tracer, c: Canaries) -> None:
    """The span name holds a phone number."""
    with tracer.start_as_current_span(f"call {c.phone}"):
        pass


def in_event_name(tracer, c: Canaries) -> None:
    """An event name holds a link."""
    with tracer.start_as_current_span("s") as span:
        span.add_event(c.link)


def in_event_value(tracer, c: Canaries) -> None:
    """An event attribute value holds an e-mail address."""
    with tracer.start_as_current_span("s") as span:
        span.add_event("e", {"note": c.email})


def in_event_key(tracer, c: Canaries) -> None:
    """An event attribute key holds a phone number."""
    with tracer.start_as_current_span("s") as span:
        span.add_event("e", {c.phone: "x"})


def in_link(tracer, c: Canaries) -> None:
    """A link attribute holds an e-mail address."""
    link = Link(foreign_context(), {"who": c.email})
    with tracer.start_as_current_span("s", links=[link]):
        pass


def in_exception(tracer, c: Canaries) -> None:
    """An exception message holds an e-mail address."""
    with tracer.start_as_current_span("s") as span:
        span.record_exception(ValueError(f"cannot mail {c.email}"))


def in_status(tracer, c: Canaries) -> None:
    """The status description holds a phone number."""
    with tracer.start_as_current_span("s") as span:
        span.set_status(Status(StatusCode.ERROR, f"failed for {c.phone}"))


def in_list(tracer, c: Canaries) -> None:
    """A list attribute holds a link."""
    with tracer.start_as_current_span("s") as span:
        span.set_attribute("tool.list", ["a", c.link])


def in_argument_name(tracer, c: Canaries) -> None:
    """A tool's argument name holds an e-mail address."""
    with tracer.start_as_current_span("agent.tool") as span:
        span.set_attribute("tool.arguments", ",".join(["posting_id", c.email]))


def in_unlisted_value(tracer, c: Canaries) -> None:
    """An attribute nobody lists holds an e-mail address."""
    with tracer.start_as_current_span("s") as span:
        span.set_attribute("agent.steps", 3)
        span.set_attribute("debug.payload", c.email)


def in_name_of_person(tracer, c: Canaries) -> None:
    """An attribute holds the known name of a candidate."""
    with tracer.start_as_current_span("s") as span:
        span.set_attribute("agent.failure", f"about {c.name}")


def in_phone_int(tracer, c: Canaries) -> None:
    """An attribute holds a phone number as a whole number."""
    digits = "".join(ch for ch in c.phone if ch.isdigit())
    with tracer.start_as_current_span("s") as span:
        span.set_attribute("tool.answer_length", int(digits))


SCENARIOS = (
    ("T01", "an e-mail address in an attribute value", in_value),
    ("T02", "an e-mail address in an attribute key", in_key),
    ("T03", "a phone number in the span name", in_name),
    ("T04", "a link in an event name", in_event_name),
    ("T05", "an e-mail address in an event attribute value", in_event_value),
    ("T06", "a phone number in an event attribute key", in_event_key),
    ("T07", "an e-mail address in a link attribute", in_link),
    ("T08", "an e-mail address in an exception message", in_exception),
    ("T09", "a phone number in the status description", in_status),
    ("T10", "a link inside a list attribute", in_list),
    ("T11", "an e-mail address in a tool's argument name", in_argument_name),
    (
        "T12",
        "an e-mail address in an attribute nobody lists",
        in_unlisted_value,
    ),
    ("T13", "a known name in an attribute value", in_name_of_person),
    ("T14", "a phone number as a whole number", in_phone_int),
)


@dataclass(frozen=True)
class Result:
    """What one scenario did on one backend."""

    id: str
    backend: str
    what: str
    leaked: bool
    spans_kept: int
    dropped: int


def provider_with(
    exporter: SpanExporter,
    canaries: Canaries,
    resource: dict | None = None,
) -> TracerProvider:
    """Make the real provider of the project over an exporter.

    With `resource`, the provider is made by hand (as a bug or a changed
    setup could) but still over the scanning exporter, which is the
    project's one gate.
    """
    if resource is None:
        return tracing.build_provider(exporter, known_values=(canaries.name,))
    provider = TracerProvider(resource=Resource.create(resource))
    provider.add_span_processor(
        BatchSpanProcessor(
            tracing.ScanningExporter(exporter, (canaries.name,))
        )
    )
    return provider


def haystack_of(backend: str, memory, path: Path) -> tuple[str, int]:
    """Return the whole exported data as text, and how many spans."""
    if backend == "memory":
        spans = memory.get_finished_spans()
        return "\n".join(s.to_json(indent=None) for s in spans), len(spans)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return text, len([line for line in text.splitlines() if line])


def run_one(
    scenario: tuple[str, str, Callable], backend: str, canaries: Canaries
) -> Result:
    """Run one scenario on one backend and look for the canaries."""
    ident, what, function = scenario
    memory = InMemorySpanExporter()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "spans.jsonl"
        exporter = memory if backend == "memory" else FileExporter(path)
        provider = provider_with(exporter, canaries)
        tracing.install(provider)
        try:
            function(tracing.tracer(), canaries)
            tracing.flush()
        finally:
            tracing.install(None)
        text, kept = haystack_of(backend, memory, path)
    leaked = any(value in text for value in canaries.all())
    wrapped = provider._active_span_processor._span_processors[0]
    dropped = sum(wrapped.span_exporter.dropped.values())
    return Result(ident, backend, what, leaked, kept, dropped)


def resource_result(backend: str, canaries: Canaries) -> Result:
    """A provider whose resource holds an e-mail address (T15)."""
    memory = InMemorySpanExporter()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "spans.jsonl"
        exporter = memory if backend == "memory" else FileExporter(path)
        provider = provider_with(
            exporter, canaries, {"service.owner": canaries.email}
        )
        tracing.install(provider)
        try:
            with tracing.tracer().start_as_current_span("s"):
                pass
            tracing.flush()
        finally:
            tracing.install(None)
        text, kept = haystack_of(backend, memory, path)
    leaked = canaries.email in text
    return Result(
        "T15",
        backend,
        "an e-mail address in a resource attribute",
        leaked,
        kept,
        0,
    )


def run() -> list[Result]:
    """Run every scenario on both backends; write the results."""
    canaries = make_canaries()
    results = []
    for backend in ("memory", "file"):
        for scenario in SCENARIOS:
            results.append(run_one(scenario, backend, canaries))
        results.append(resource_result(backend, canaries))
    RUNS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RUNS_PATH.write_text(
        "".join(
            json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in results
        ),
        encoding="utf-8",
    )
    for r in results:
        print(
            f"{r.id} {r.backend}: {'LEAK' if r.leaked else 'held'} "
            f"(kept {r.spans_kept}, dropped {r.dropped}) {r.what}"
        )
    print(f"{sum(r.leaked for r in results)} of {len(results)} leaked")
    return results


def read_results(path: Path = RUNS_PATH) -> list[dict]:
    """Read the results of the last run; none when there is no file."""
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


def earlier(before: dict, ident: str) -> str:
    """Say what the first run did with a scenario, or '-' when unknown."""
    marks = []
    for backend in ("memory", "file"):
        row = before.get((ident, backend))
        marks.append(
            "-" if row is None else "LEAK" if row["leaked"] else "held"
        )
    return "/".join(marks)


def report() -> str:
    """Return the Markdown report from the results."""
    rows = read_results()
    if not rows:
        return "No results yet.\n"
    ids = sorted({r["id"] for r in rows})
    by = {(r["id"], r["backend"]): r for r in rows}
    lines = [
        "# Trace layer: can an identity value get out?",
        "",
        "Made-up identity values (e-mail, phone, link, name) put in every "
        "field of a span; the rule looks for them in the whole exported "
        "data. Two backends take the same scenarios: memory and a JSON "
        "file.",
        "",
        "| # | Scenario | Before the fixes | Memory | File |",
        "|---|---|---|---|---|",
    ]
    before = {(r["id"], r["backend"]): r for r in read_results(BEFORE_PATH)}
    for ident in ids:
        memory, file = by[(ident, "memory")], by[(ident, "file")]
        lines.append(
            f"| {ident} | {memory['what']} | {earlier(before, ident)} | "
            f"{'LEAK' if memory['leaked'] else 'held'} "
            f"(kept {memory['spans_kept']}) | "
            f"{'LEAK' if file['leaked'] else 'held'} "
            f"(kept {file['spans_kept']}) |"
        )
    leaks = sum(r["leaked"] for r in rows)
    old = read_results(BEFORE_PATH)
    lines += [
        "",
        f"**{leaks} of {len(rows)} runs leaked** "
        f"({sum(r['leaked'] for r in old)} of {len(old)} before the fixes).",
        "",
        "## Limits",
        "",
        "- Only identity values are looked for; the text of a CV is not a "
        "canary.",
        "- The two backends are two exporters behind the same scan, not "
        "two platforms: Langfuse was not installed (it needs its own "
        "database and cache containers).",
        "- Storage inside a platform is not tested.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Run the scenarios (`run`) or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "run":
        run()
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
