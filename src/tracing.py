"""Traces of the agent's steps, written to Phoenix without identity.

Every agent step and every tool call is a span (`agent.run`, `agent.think`,
`agent.tool`). Spans leave through OpenTelemetry to Phoenix's gRPC port,
and every span passes the identity scan (src/identity/scan.py) before it
is exported. A span with a finding is dropped whole, never sent, and only
the kinds found are counted and logged, never the values: a finished span
is read-only, so it cannot be redacted afterwards.

The scan is part of `build_provider`; no argument turns it off, so there is
no provider that exports unscanned spans. Spans carry names, counts, flags
and durations, not prompts, replies or tool arguments; the scan is the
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

import config
from src.identity import scan as identity_scan

log = logging.getLogger(__name__)

# Phoenix files spans under the project named by this resource attribute.
PROJECT_ATTRIBUTE = "openinference.project.name"

_provider: TracerProvider | None = None


def span_text(span: ReadableSpan) -> str:
    """Join everything a span would write: name, attributes and events."""
    parts = [span.name]
    parts.extend(str(value) for value in (span.attributes or {}).values())
    for event in span.events:
        parts.append(event.name)
        parts.extend(str(value) for value in (event.attributes or {}).values())
    return "\n".join(parts)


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

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Export the clean spans; drop and count the others by kind."""
        clean = []
        for span in spans:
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
    """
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
