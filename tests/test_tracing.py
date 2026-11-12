import asyncio
import logging
from collections.abc import Iterator

import pytest
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

import config
from src import tracing
from src.identity import scan
from tests.test_react_agent import ScriptedChat, final, run_agent, tool_call

EMAIL = "anna.k@example.org"
NAME = "Zeynep Arslan"


@pytest.fixture
def memory() -> Iterator[InMemorySpanExporter]:
    """Trace into memory through the real provider, scan included."""
    exporter = InMemorySpanExporter()
    tracing.install(tracing.build_provider(exporter, known_values=(NAME,)))
    yield exporter
    tracing.install(None)


def exported(memory: InMemorySpanExporter) -> list[ReadableSpan]:
    tracing.flush()
    return list(memory.get_finished_spans())


def leak_one_span() -> None:
    """Emit a clean span and two spans a bug fills with identity."""
    tracer = tracing.tracer()
    with tracer.start_as_current_span("clean") as span:
        span.set_attribute("candidate.code", "C-1042")
    with tracer.start_as_current_span("email_leak") as span:
        span.set_attribute("mail.to", EMAIL)
    with tracer.start_as_current_span("name_leak") as span:
        span.set_attribute("note", f"hello {NAME}")


def test_a_run_leaves_a_connected_trace_of_its_steps(
    memory: InMemorySpanExporter,
) -> None:
    chat = ScriptedChat(
        tool_call("rank_candidates", posting_id="P-1"), final("done")
    )
    asyncio.run(run_agent(chat))
    spans = exported(memory)
    names = sorted(s.name for s in spans)
    assert names == ["agent.run", "agent.think", "agent.think", "agent.tool"]
    root = next(s for s in spans if s.name == "agent.run")
    assert root.parent is None
    assert {s.parent.span_id for s in spans if s is not root} == {
        root.context.span_id
    }
    assert len({s.context.trace_id for s in spans}) == 1
    tool = next(s for s in spans if s.name == "agent.tool")
    assert tool.attributes["tool.name"] == "rank_candidates"
    assert tool.attributes["tool.ok"] is True


def test_a_trace_holds_no_prompt_reply_or_argument_value(
    memory: InMemorySpanExporter,
) -> None:
    chat = ScriptedChat(
        tool_call("rank_candidates", posting_id="P-77"),
        final("the secret reply"),
    )
    asyncio.run(run_agent(chat))
    text = "\n".join(tracing.span_text(s) for s in exported(memory))
    assert "P-77" not in text
    assert "secret reply" not in text
    assert "posting_id" in text  # names of the arguments only


def test_spans_with_identity_are_dropped_and_the_rest_sent(
    memory: InMemorySpanExporter,
) -> None:
    leak_one_span()
    spans = exported(memory)
    assert [s.name for s in spans] == ["clean"]
    text = "\n".join(tracing.span_text(s) for s in spans)
    assert EMAIL not in text and NAME not in text


def test_the_drop_log_names_kinds_and_never_values(
    memory: InMemorySpanExporter, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="src.tracing"):
        leak_one_span()
        exported(memory)
    assert "email" in caplog.text and "known" in caplog.text
    assert EMAIL not in caplog.text and NAME not in caplog.text


def test_without_the_scan_the_leak_test_fails(
    memory: InMemorySpanExporter, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A mutant: the scan finds nothing. The identity then reaches the
    # exporter, which is exactly what the tests above would catch.
    monkeypatch.setattr(scan, "scan", lambda text, known=(): set())
    leak_one_span()
    text = "\n".join(tracing.span_text(s) for s in exported(memory))
    assert EMAIL in text and NAME in text


def test_no_provider_exports_spans_unscanned() -> None:
    exporter = InMemorySpanExporter()
    provider = tracing.build_provider(exporter)
    processor = provider._active_span_processor._span_processors[0]
    assert isinstance(processor.span_exporter, tracing.ScanningExporter)


def test_tracing_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(config.TRACING_VARIABLE, raising=False)
    assert tracing.enable() is False
    with tracing.tracer().start_as_current_span("x") as span:
        assert not span.is_recording()


def test_the_switch_installs_a_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(config.TRACING_VARIABLE, "1")
    try:
        assert tracing.enable() is True
        with tracing.tracer().start_as_current_span("x") as span:
            assert span.is_recording()
    finally:
        tracing.install(None)
