"""Experiment: does a trace reach Phoenix, and is identity kept out of it?

Two runs send the same trace, in which a deliberate bug puts a candidate's
e-mail address into a span attribute:

- "scanned": spans pass an identity scan before they are exported. A span
  that holds an identity value is dropped, not sent.
- "control": the same trace without the scan. It must show the leak;
  otherwise an empty result for the scanned run would prove nothing.

Phoenix is then asked for every stored span of each project, and the
stored text is searched for the canary values. Canaries are fake identity
values made with Faker; they are never printed, only counted.

This is a prototype for the research item. The real scan belongs to the
monitoring work, where it is written for the actual span attributes.

Run with Phoenix up (`task up`): `uv run python -m eval.experiments.
phoenix_check`. Both projects are deleted from Phoenix afterwards,
unless the run is started with --keep, which leaves them there to look
at in the Phoenix page (http://localhost:6006).
"""

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass, field

from faker import Faker
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SpanExporter,
    SpanExportResult,
)

PHOENIX_URL = "http://localhost:6006"
OTLP_ENDPOINT = "localhost:4317"
# Phoenix files spans under the project named by this resource attribute.
PROJECT_ATTRIBUTE = "openinference.project.name"

SEED = 20261109
# Any address or phone-like number is identity, canary or not. The
# patterns are deliberately loose: a false alarm costs one dropped span.
EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_PATTERN = re.compile(r"\+?\d[\d\s().-]{7,}\d")

# How long to wait for Phoenix to store the spans of one run.
WAIT_SECONDS = 20


@dataclass(frozen=True)
class Canaries:
    """Fake identity values that must never appear in a stored trace."""

    name: str
    email: str
    phone: str

    def values(self) -> tuple[str, ...]:
        """Return the values to search for."""
        return (self.name, self.email, self.phone)


def make_canaries(seed: int = SEED) -> Canaries:
    """Make one fake identity, the same on every run with the same seed.

    Args:
        seed: The Faker seed.

    Returns:
        A name, an e-mail address in a reserved domain and a phone number
        in a fictional range.
    """
    fake = Faker("en_US")
    fake.seed_instance(seed)
    return Canaries(
        name=fake.name(),
        email=f"{fake.user_name()}@example.org",
        phone=f"+1 555 01{fake.random_int(min=0, max=99):02d}",
    )


class IdentityScan:
    """Finds identity in text.

    It looks for the known canaries and for anything that looks like an
    e-mail address or a phone number.
    """

    def __init__(self, canaries: Canaries) -> None:
        """Remember the canary values to look for."""
        self._canaries = canaries.values()

    def hits(self, text: str) -> int:
        """Count the identity findings in a text.

        Args:
            text: Any text, such as a span attribute value.

        Returns:
            The number of findings; never the matched values.
        """
        found = sum(1 for value in self._canaries if value in text)
        found += len(EMAIL_PATTERN.findall(text))
        found += len(PHONE_PATTERN.findall(text))
        return found


def span_text(span: ReadableSpan) -> str:
    """Join everything a span would write: name, attributes and events."""
    parts = [span.name]
    parts.extend(str(value) for value in (span.attributes or {}).values())
    for event in span.events:
        parts.append(event.name)
        parts.extend(str(value) for value in (event.attributes or {}).values())
    return "\n".join(parts)


class ScanningExporter(SpanExporter):
    """Passes spans on to another exporter unless they hold identity.

    A span with a finding is dropped whole. Redacting it instead is not
    possible here: a finished span is read-only, so a redaction would have
    to happen where the span is made.
    """

    def __init__(self, inner: SpanExporter, scan: IdentityScan) -> None:
        """Wrap an exporter with a scan; the dropped count starts at 0."""
        self._inner = inner
        self._scan = scan
        self.dropped = 0

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Export the clean spans and count the dropped ones."""
        clean = [s for s in spans if self._scan.hits(span_text(s)) == 0]
        self.dropped += len(spans) - len(clean)
        if not clean:
            return SpanExportResult.SUCCESS
        return self._inner.export(clean)

    def shutdown(self) -> None:
        """Shut the wrapped exporter down."""
        self._inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        """Flush the wrapped exporter."""
        return self._inner.force_flush(timeout_millis)


def emit_trace(provider: TracerProvider, canaries: Canaries) -> None:
    """Make a small ranking trace in which one span leaks an e-mail address.

    The root and the first child carry only a pseudonymous candidate code.
    The last child stands for a bug: it writes the e-mail address.
    """
    tracer = provider.get_tracer("phoenix_check")
    with tracer.start_as_current_span("rank_candidates") as root:
        root.set_attribute("job.id", "J-001")
        root.set_attribute("pool.size", 3)
        with tracer.start_as_current_span("extract_profile") as child:
            child.set_attribute("candidate.code", "C-1042")
            child.set_attribute("profile.skills", "Python, FastAPI")
        with tracer.start_as_current_span("invitation_preview") as bug:
            bug.set_attribute("candidate.code", "C-1042")
            bug.set_attribute("mail.to", canaries.email)


def http(method: str, path: str) -> dict:
    """Call the Phoenix REST API and return the JSON answer, if any."""
    request = urllib.request.Request(PHOENIX_URL + path, method=method)
    with urllib.request.urlopen(request, timeout=10) as response:
        body = response.read()
    return json.loads(body) if body else {}


def stored_spans(project: str) -> list[dict]:
    """Read every span Phoenix has stored for a project."""
    quoted = urllib.parse.quote(project)
    found: list[dict] = []
    cursor = ""
    while True:
        query = "?limit=100" + (f"&cursor={cursor}" if cursor else "")
        page = http("GET", f"/v1/projects/{quoted}/spans{query}")
        found.extend(page["data"])
        cursor = page.get("next_cursor") or ""
        if not cursor:
            return found


def wait_for_spans(project: str, expected: int) -> list[dict]:
    """Poll Phoenix until it holds the expected number of spans or time is up.

    A missing project is read as "nothing stored yet", not as an error.
    """
    deadline = time.monotonic() + WAIT_SECONDS
    spans: list[dict] = []
    while time.monotonic() < deadline:
        try:
            spans = stored_spans(project)
        except urllib.error.HTTPError:
            spans = []
        if len(spans) >= expected:
            break
        time.sleep(1)
    return spans


@dataclass
class Result:
    """What one run left in Phoenix."""

    label: str
    stored: int = 0
    traces: int = 0
    connected: bool = False
    dropped: int = 0
    canary_hits: int = 0
    names: list[str] = field(default_factory=list)


def run(
    label: str, canaries: Canaries, scanned: bool, expected: int
) -> Result:
    """Send the trace once and read back what Phoenix stored.

    Args:
        label: The run name; it is also the Phoenix project name.
        canaries: The fake identity the trace leaks.
        scanned: Whether spans pass the identity scan before export.
        expected: How many spans Phoenix should end up with.

    Returns:
        The counts for the run.
    """
    # Start from an empty project. Phoenix stores spans a moment after it
    # receives them, so old spans from an earlier run would satisfy the wait
    # below at once, and the new ones would arrive after the cleanup.
    delete_project(label)
    exporter: SpanExporter = OTLPSpanExporter(
        endpoint=OTLP_ENDPOINT, insecure=True
    )
    scan_exporter = ScanningExporter(exporter, IdentityScan(canaries))
    provider = TracerProvider(
        resource=Resource.create({PROJECT_ATTRIBUTE: label})
    )
    provider.add_span_processor(
        BatchSpanProcessor(scan_exporter if scanned else exporter)
    )
    emit_trace(provider, canaries)
    provider.shutdown()
    spans = wait_for_spans(label, expected)
    text = json.dumps(spans)
    hits = sum(text.count(value) for value in canaries.values())
    span_ids = {span["context"]["span_id"] for span in spans}
    return Result(
        label=label,
        stored=len(spans),
        traces=len({span["context"]["trace_id"] for span in spans}),
        # Every span but the root must point at a span that is stored.
        connected=sum(1 for s in spans if s["parent_id"] not in span_ids) == 1,
        dropped=scan_exporter.dropped,
        canary_hits=hits,
        names=sorted(span["name"] for span in spans),
    )


def delete_project(name: str) -> None:
    """Delete a project and its spans from Phoenix, if it exists."""
    for project in http("GET", "/v1/projects")["data"]:
        if project["name"] == name:
            http("DELETE", f"/v1/projects/{project['id']}")


def main() -> int:
    """Run both scenarios, print the counts and return the exit code."""
    keep = "--keep" in sys.argv[1:]
    canaries = make_canaries()
    # The trace has three spans. The scan drops the leaking one.
    scanned = run("phoenix-check-scanned", canaries, True, expected=2)
    control = run("phoenix-check-control", canaries, False, expected=3)
    for result in (scanned, control):
        print(
            f"{result.label}: stored={result.stored} "
            f"traces={result.traces} connected={result.connected} "
            f"dropped={result.dropped} canary_hits={result.canary_hits} "
            f"spans={result.names}"
        )
        if not keep:
            delete_project(result.label)
    trace_visible = (
        scanned.stored == 2
        and scanned.dropped == 1
        and scanned.traces == 1
        and scanned.connected
    )
    identity_absent = scanned.canary_hits == 0
    control_leaks = control.canary_hits > 0
    print(f"trace visible: {trace_visible}")
    print(f"identity absent in the scanned run: {identity_absent}")
    print(f"control shows the leak (the check can fail): {control_leaks}")
    return 0 if trace_visible and identity_absent and control_leaks else 1


if __name__ == "__main__":
    sys.exit(main())
