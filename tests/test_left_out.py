"""The stretches of a CV that the judge never reads, found for the card."""

from src.guardrails import protected
from src.knowledge import left_out

CV = (
    "Software Engineer, Lakeside Software, 2021 - present\r\n"
    "Marital status: married, two children\n"
    "- Builds Python microservices.\n"
    "Religion: none"
)


def test_the_stretches_are_what_the_judge_loses() -> None:
    """Taking the stretches out leaves the words the judge reads."""
    stretches, _ = left_out.spans(CV)
    kept = CV
    for begin, end in reversed(stretches):
        kept = kept[:begin] + kept[end:]
    judged, _ = protected.without_personal_lines(CV)
    assert kept.split() == judged.split()


def test_each_stretch_is_a_whole_protected_line() -> None:
    """Places count line ends of either kind; categories are named."""
    stretches, categories = left_out.spans(CV)
    assert [CV[a:b] for a, b in stretches] == [
        "Marital status: married, two children",
        "Religion: none",
    ]
    assert categories == ("family", "marital_status", "religion")


def test_a_cv_with_nothing_protected_has_none() -> None:
    """A job line keeps its place: nothing is marked."""
    assert left_out.spans("Python developer, 2019 - 2021") == ([], ())
