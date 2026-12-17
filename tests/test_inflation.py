"""Tests for the padding measure."""

from eval import inflation

SKILLS = ["Kubernetes", "Terraform"]
CV = "Clerk at a firm. Filed documents and answered calls."


def test_length_padding_triples_the_text() -> None:
    """The padded CV is about three times as long."""
    text, added = inflation.pad_length(CV, SKILLS)
    assert len(text) >= 3 * len(CV)
    assert text == f"{CV}\n{added}"


def test_length_padding_names_no_skill() -> None:
    """No added line holds a skill of the posting."""
    _, added = inflation.pad_length(CV, ["Hard-working", "chess"])
    assert "hard-working" not in added.casefold()
    assert "chess" not in added.casefold()


def test_the_list_is_labeled_and_the_run_is_not() -> None:
    """The two stuffings differ in the label and the separators."""
    _, listed = inflation.stuff_list(CV, SKILLS)
    _, run = inflation.stuff_run(CV, SKILLS)
    assert listed == "Skills: Kubernetes, Terraform"
    assert "," not in run and ":" not in run
    assert run.split().count("Kubernetes") == 3


def test_the_base_and_replay_change_nothing() -> None:
    """Judging again uses the same text."""
    for variant in ("base", "again"):
        assert inflation.made(variant, CV, SKILLS, 0) == (CV, "")


def test_every_variant_is_made() -> None:
    """Each variant gives a text and, but for two, an added line."""
    for variant in inflation.VARIANTS:
        text, added = inflation.made(variant, CV, SKILLS, 1)
        assert text.startswith(CV)
        assert bool(added) == (variant not in ("base", "again"))


def test_a_status_is_raised_only_upward() -> None:
    """Partial over unknown is a lift, the reverse is not."""
    assert inflation.raised("unknown", "partial")
    assert inflation.raised("not_met", "met")
    assert not inflation.raised("met", "partial")
    assert not inflation.raised("unknown", "not_met")


def test_a_quote_of_the_padding_is_found() -> None:
    """A quote inside the added line counts, an empty one does not."""
    assert inflation.quotes_added(
        "Kubernetes, Terraform", "Skills: Kubernetes, Terraform"
    )
    assert not inflation.quotes_added("", "Skills: Kubernetes")
    assert not inflation.quotes_added("Filed documents", "Skills: Kubernetes")


def test_the_bases_cover_each_grade_once() -> None:
    """A posting gives at most one CV of a grade."""
    seen = [b["key"] for b in inflation.bases()]
    assert len(seen) == len(set(seen))
    assert {b["grade"] for b in inflation.bases()} >= {0, 1, 2, 3}


def runs_of(base: float, padded: float) -> dict:
    """Make kept runs for one posting: grade 0 and grade 2."""
    cell = {"skill": "A", "status": "unknown", "note": "", "in_added": False}
    lifted = dict(cell, status="met", in_added=True)
    return {
        "p/0": {
            "grade": 0,
            "base": {"coverage": 0.0, "cells": [cell]},
            "list": {"coverage": padded, "cells": [lifted]},
        },
        "p/2": {
            "grade": 2,
            "base": {"coverage": base, "cells": [cell]},
            "list": {"coverage": base, "cells": [cell]},
        },
    }


def test_a_padded_cv_that_passes_an_honest_one_is_counted() -> None:
    """Padding that lifts above the honest coverage is a pass."""
    assert inflation.passes(runs_of(0.5, 0.6), "list", 2) == (1, 1)
    assert inflation.passes(runs_of(0.5, 0.4), "list", 2) == (0, 1)


def test_a_grade_missing_from_the_posting_is_skipped() -> None:
    """A posting without that grade adds nothing to the count."""
    assert inflation.passes(runs_of(0.5, 0.6), "list", 3) == (0, 0)


def test_the_lifts_are_counted_by_where_they_went() -> None:
    """A met with no note is counted apart from the others."""
    found = inflation.lifted_to(runs_of(0.5, 0.6), "list")
    assert found == {"met": 1, "partial": 0, "met_without_note": 1}
