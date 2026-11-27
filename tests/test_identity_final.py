"""Tests of the closing chain's order and error handling; no step runs."""

import importlib.util

import pytest

from eval import identity_final as final


class Runner:
    """A stand-in that records what ran and fails the named steps."""

    def __init__(self, *failing: str) -> None:
        self.failing = failing
        self.ran: list[str] = []
        self.events: list[str] = []

    def __call__(self, step: final.Step) -> int:
        self.ran.append(step.name)
        self.events.append(step.name)
        return int(step.name in self.failing)

    def tagger(self) -> str:
        self.events.append("tagger up")
        return "server"

    def stop(self, server: str) -> None:
        self.events.append("tagger down")


def run(names: list[str], runner: Runner) -> list[str]:
    """Run the named steps with the stand-ins."""
    return final.run_steps(
        final.chosen(names, None),
        run=runner,
        tagger=runner.tagger,
        stop_tagger=runner.stop,
    )


def test_every_step_names_a_module_that_exists() -> None:
    for step in final.STEPS:
        assert importlib.util.find_spec(step.words[0]) is not None


def test_a_report_follows_its_run() -> None:
    names = [s.name for s in final.STEPS]
    assert names.index("holdout-ocr") < names.index("holdout-tag")
    assert names.index("holdout-judge") < names.index("holdout-report")
    assert names.index("format-pdf") < names.index("format-pdf-report")


def test_the_holdout_is_run_as_a_second_run() -> None:
    """The first run's report is not written over."""
    for step in final.STEPS:
        if step.words[0] == "eval.identity_holdout":
            assert "--again" in step.words


def test_a_failed_step_does_not_stop_the_rest() -> None:
    runner = Runner("fuzz")
    assert run(["fuzz", "gate"], runner) == ["fuzz"]
    assert runner.ran == ["fuzz", "gate"]


def test_the_tagger_runs_only_around_its_step() -> None:
    runner = Runner("hybrid-tag")
    run(["hybrid-ocr", "hybrid-tag", "hybrid-report"], runner)
    assert runner.events == [
        "hybrid-ocr",
        "tagger up",
        "hybrid-tag",
        "tagger down",
        "hybrid-report",
    ]


def test_resume_starts_at_the_named_step() -> None:
    steps = final.chosen(None, "format-pdf")
    assert steps[0].name == "format-pdf" and steps[-1].name == "demo-check"


def test_an_unknown_step_is_refused() -> None:
    with pytest.raises(ValueError):
        final.chosen(["nope"], None)
