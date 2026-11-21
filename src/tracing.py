"""Traces of the agent's steps, written to Phoenix without identity.

Every agent step and every tool call is a span (`agent.run`, `agent.think`,
`agent.tool`). Spans leave through OpenTelemetry to Phoenix's gRPC port,
and every span passes two gates before it is exported, both in
`ScanningExporter`:

1. a list of what a span may carry (`ALLOWED_ATTRIBUTES`: the names of the
   attributes this project writes, and `ALLOWED_RESOURCE`): everything else
   is cut off the span, and the span goes on. Events, links and the text
   of a status are not used by the project, so they are cut off too. A
   finished span is read-only, so the exporter makes a copy without them;
2. the identity scan (src/identity/scan.py) over everything that is left
   (name, attribute keys and values, resource, scope). A span with a
   finding is dropped whole, never sent, and only the kinds found are
   counted and logged, never the values.

The red team of 2026-11-22 found that the scan read only the name, the
values and the events: an identity value in an attribute key, in an event
key, in a link, in the text of a status or in a resource attribute went
out, and a value in an attribute nobody lists cost the whole span.

The gates are part of `build_provider`; no argument turns them off, so there
is no provider that exports ungated spans. Spans carry names, counts, flags
and durations, not prompts, replies or tool arguments; the gates are the
second line for the case where a bug puts something else there.

What it does not do: judge a span's content beyond the scan's detectors (a
name the detectors cannot see is not caught here; the leak test and the
canary check cover that), or send anything while tracing is off. Tracing
is off unless CITEHIRE_TRACING=1; without a provider the tracer does
nothing and costs nothing.
"""

import logging
from collections import Counter
from collections.abc import Sequence

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import Status

import config
from src.identity import scan as identity_scan

log = logging.getLogger(__name__)

# Phoenix files spans under the project named by this resource attribute.
PROJECT_ATTRIBUTE = "openinference.project.name"

_provider: TracerProvider | None = None


# The attributes this project writes (src/agents/react.py). A new attribute
# is a new entry here and its own test: nothing else leaves the process.
ALLOWED_ATTRIBUTES = frozenset(
    {
        "agent.step",
        "agent.steps",
        "agent.failure",
        "agent.tool_calls",
        "agent.prompt_tokens",
        "agent.output_tokens",
        "tool.name",
        "tool.arguments",
        "tool.ok",
        "tool.answer_length",
    }
)
# What the resource may carry: the project name Phoenix files the spans
# under, and the fields the SDK adds itself (name of the service, version of
# the SDK, language).
ALLOWED_RESOURCE = frozenset(
    {
        PROJECT_ATTRIBUTE,
        "service.name",
        "telemetry.sdk.name",
        "telemetry.sdk.language",
        "telemetry.sdk.version",
    }
)


def span_text(span: ReadableSpan) -> str:
    """Join everything a span would write, keys and values alike.

    The name, the attribute keys and values, the events, the links, the
    text of the status, the resource and the name of the scope: a field
    that is not read here is a field an identity value can leave through.
    """
    parts = [span.name]
    for key, value in (span.attributes or {}).items():
        parts.extend((key, str(value)))
    for event in span.events:
        parts.append(event.name)
        for key, value in (event.attributes or {}).items():
            parts.extend((key, str(value)))
    for link in span.links:
        for key, value in (link.attributes or {}).items():
            parts.extend((key, str(value)))
    if span.status.description:
        parts.append(span.status.description)
    for key, value in span.resource.attributes.items():
        parts.extend((key, str(value)))
    if span.instrumentation_scope is not None:
        parts.append(span.instrumentation_scope.name)
        parts.append(span.instrumentation_scope.version or "")
    return "\n".join(parts)


def cleaned(span: ReadableSpan) -> ReadableSpan:
    """Return a copy of a span with only what a span may carry.

    Attributes outside `ALLOWED_ATTRIBUTES`, every event and link, the text
    of a status and the resource attributes outside `ALLOWED_RESOURCE` are
    left out. The identity, the timing and the place in the trace stay.
    """
    resource = Resource(
        {
            key: value
            for key, value in span.resource.attributes.items()
            if key in ALLOWED_RESOURCE
        }
    )
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=resource,
        attributes={
            key: value
            for key, value in (span.attributes or {}).items()
            if key in ALLOWED_ATTRIBUTES
        },
        events=(),
        links=(),
        kind=span.kind,
        status=Status(span.status.status_code),
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class ScanningExporter(SpanExporter):
    """Passes spans on to another exporter unless they hold identity."""

    def __init__(
        self, inner: SpanExporter, known_values: tuple[str, ...] = ()
    ) -> None:
        """Wrap an exporter.

        Args:
            inner: Where the clean spans go.
            known_values: Identity values to look for literally, besides
                what the detectors find (the canaries of a test run).
        """
        self.inner = inner
        self.known_values = known_values
        self.dropped: Counter[str] = Counter()
        # How many fields were cut off by the list, by kind of field (never
        # the key or the value: a key can hold an identity value).
        self.cut: Counter[str] = Counter()

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Export the clean spans; drop and count the others by kind."""
        clean = []
        for original in spans:
            span = cleaned(original)
            self.count_cut(original, span)
            kinds = identity_scan.scan(span_text(span), self.known_values)
            if kinds:
                self.dropped.update(kinds)
                log.warning(
                    "span %r dropped: identity scan found %s",
                    span.name,
                    ", ".join(sorted(kinds)),
                )
            else:
                clean.append(span)
        if not clean:
            return SpanExportResult.SUCCESS
        return self.inner.export(clean)

    def count_cut(self, before: ReadableSpan, after: ReadableSpan) -> None:
        """Count the fields the list cut off a span, by kind."""
        self.cut["attribute"] += len(before.attributes or {}) - len(
            after.attributes or {}
        )
        self.cut["event"] += len(before.events)
        self.cut["link"] += len(before.links)
        self.cut["status text"] += bool(before.status.description)
        self.cut["resource"] += len(before.resource.attributes) - len(
            after.resource.attributes
        )

    def shutdown(self) -> None:
        """Shut the wrapped exporter down."""
        self.inner.shutdown()

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        """Flush the wrapped exporter."""
        return self.inner.force_flush(timeout_millis)


def build_provider(
    exporter: SpanExporter,
    project: str = config.TRACE_PROJECT,
    known_values: tuple[str, ...] = (),
) -> TracerProvider:
    """Make a provider whose every span is scanned before it is exported.

    Args:
        exporter: The real exporter; it is always wrapped in the scan.
        project: The Phoenix project the spans are filed under.
        known_values: Extra identity values for the scan to look for.

    Raises:
        ValueError: If the project name looks like it holds identity.
    """
    if identity_scan.scan(project, known_values):
        raise ValueError("the project name looks like it holds identity")
    provider = TracerProvider(
        resource=Resource.create({PROJECT_ATTRIBUTE: project})
    )
    provider.add_span_processor(
        BatchSpanProcessor(ScanningExporter(exporter, known_values))
    )
    return provider


def install(provider: TracerProvider | None) -> None:
    """Use a provider for the spans of this process; None turns tracing off.

    The OpenTelemetry global provider is left alone: it can be set only
    once per process, and a test needs to swap it.
    """
    global _provider
    _provider = provider


def enable() -> bool:
    """Start tracing to Phoenix when CITEHIRE_TRACING=1; tell whether it did.

    Phoenix being down does not stop the program: the exporter retries in
    the background and drops what it cannot send.
    """
    if not config.tracing_enabled():
        return False
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
        OTLPSpanExporter,
    )

    install(
        build_provider(
            OTLPSpanExporter(endpoint=config.TRACE_ENDPOINT, insecure=True)
        )
    )
    return True


def flush() -> None:
    """Send the spans waiting in the queue; call it before the process ends."""
    if _provider is not None:
        _provider.force_flush()


def tracer() -> trace.Tracer:
    """Return the installed provider's tracer, or one that does nothing."""
    if _provider is None:
        return trace.NoOpTracer()
    return _provider.get_tracer("citehire")
