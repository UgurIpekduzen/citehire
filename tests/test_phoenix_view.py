from eval.experiments.phoenix_view import (
    HIDDEN,
    bar,
    format_duration,
    render,
)


def span(
    name: str,
    span_id: str,
    parent: str | None,
    start: str,
    end: str,
    attributes: dict,
) -> dict:
    return {
        "name": name,
        "context": {"span_id": span_id, "trace_id": "t1"},
        "parent_id": parent,
        "start_time": start,
        "end_time": end,
        "attributes": attributes,
    }


SPANS = [
    span(
        "root",
        "a",
        None,
        "2026-01-01T00:00:00.000000+00:00",
        "2026-01-01T00:00:00.001000+00:00",
        {"job.id": "J-1"},
    ),
    span(
        "child",
        "b",
        "a",
        "2026-01-01T00:00:00.000400+00:00",
        "2026-01-01T00:00:00.000600+00:00",
        {"mail.to": "who@example.org"},
    ),
]


def test_tree_is_indented_by_depth() -> None:
    lines = render(SPANS)
    assert lines[0].startswith("root")
    assert any(line.startswith("  child") for line in lines)


def test_identity_like_value_is_hidden_by_default() -> None:
    text = "\n".join(render(SPANS))
    assert "who@example.org" not in text
    assert HIDDEN in text


def test_identity_like_value_is_shown_on_request() -> None:
    assert "who@example.org" in "\n".join(render(SPANS, reveal=True))


def test_orphan_span_is_drawn_as_a_root() -> None:
    orphan = [
        span(
            "lost",
            "c",
            "missing",
            "2026-01-01T00:00:00+00:00",
            "2026-01-01T00:00:01+00:00",
            {},
        )
    ]
    assert render(orphan)[0].startswith("lost")


def test_bar_fills_the_track_for_the_whole_trace() -> None:
    assert set(bar(0, 1, 0, 1)) == {"█"}
    assert bar(0.5, 1, 0, 1).startswith("░")


def test_duration_uses_a_fitting_unit() -> None:
    assert format_duration(0.000067) == "67 µs"
    assert format_duration(0.25) == "250.0 ms"
    assert format_duration(2) == "2.00 s"
