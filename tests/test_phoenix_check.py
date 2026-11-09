from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from eval.experiments.phoenix_check import (
    IdentityScan,
    ScanningExporter,
    emit_trace,
    make_canaries,
)


def test_canaries_are_the_same_for_the_same_seed() -> None:
    assert make_canaries(1) == make_canaries(1)
    assert make_canaries(1) != make_canaries(2)


def test_scan_finds_a_canary_and_the_patterns() -> None:
    canaries = make_canaries()
    scan = IdentityScan(canaries)
    assert scan.hits(f"mail to {canaries.name}") >= 1
    assert scan.hits("someone@example.org") >= 1
    assert scan.hits("call +1 555 0142") >= 1


def test_scan_leaves_pseudonymous_text_alone() -> None:
    scan = IdentityScan(make_canaries())
    assert scan.hits("candidate C-1042 knows Python, FastAPI; 3 years") == 0


def test_scanning_exporter_drops_only_the_leaking_span() -> None:
    canaries = make_canaries()
    memory = InMemorySpanExporter()
    scanning = ScanningExporter(memory, IdentityScan(canaries))
    provider = TracerProvider(resource=Resource.create({}))
    provider.add_span_processor(SimpleSpanProcessor(scanning))
    emit_trace(provider, canaries)
    names = sorted(span.name for span in memory.get_finished_spans())
    assert names == ["extract_profile", "rank_candidates"]
    assert scanning.dropped == 1
