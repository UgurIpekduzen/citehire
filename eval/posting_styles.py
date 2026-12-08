"""Measure the requirement extraction on one need written in many layouts.

Postings change their look faster than their content: a bulleted list, then
emoji headings, a table, a paragraph that talks to the reader, a line of
labels. This module takes a few made-up needs (the skills, their importance
and one count of years) and writes each in eleven layouts, so the expected list
is known from how the posting was made, before any model output exists. The
extraction is then measured for each layout: a layout it reads worse than
the rest is a trend it does not follow yet, and a new look found in the world
is added here as one more function.

What it does not do: tell how real postings read (the text is generated and
short; `eval/results/extraction_real.md` has the real ones), or find a
layout nobody wrote down. The expected lists come from the generator, not
from a person.

Needs the model server (`task up`): `task eval-posting-styles`.
"""

import argparse
import statistics
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from eval import measure_history, postings, progress, run_extraction
from src import model_busy
from src.knowledge import job_posting


@dataclass(frozen=True)
class Need:
    """What a made-up posting asks for."""

    title: str
    required: tuple[str, ...]
    preferred: tuple[str, ...]
    # The first required skill is asked for this many years, where the
    # layout has a place for it.
    years: int = 3


NEEDS = (
    Need(
        "Machine Learning Engineer",
        ("Python", "PyTorch", "SQL", "Docker"),
        ("Kubernetes", "Airflow"),
    ),
    Need(
        "Frontend Developer",
        ("React", "TypeScript", "CSS", "Git"),
        ("Storybook", "GraphQL"),
    ),
    Need(
        "Data Analyst",
        ("SQL", "Excel", "Tableau", "Power BI"),
        ("Python", "dbt"),
    ),
)

# What every posting carries besides requirements: facts about the company,
# the tasks of the job and the benefits. None of it is a requirement.
ABOUT = (
    "About us: we are a company of 300 people and were founded in 2009. "
    "Our offices are in Istanbul and Ankara."
)
TASKS = (
    "You will build weekly reports, answer questions from the business "
    "and improve our internal tools."
)
BENEFITS = (
    "We offer private health insurance, free lunch, 26 days of leave "
    "and hybrid work."
)


def join(items: tuple[str, ...], word: str = "and") -> str:
    """Write items as "A, B and C"."""
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} {word} {items[-1]}"


def frame(need: Need, body: str) -> str:
    """Put the common parts around the body of a layout."""
    return f"{need.title}\n\n{ABOUT}\n\n{TASKS}\n\n{body}\n\n{BENEFITS}\n"


def bullets(need: Need) -> tuple[str, bool]:
    """Headings and a bullet for each skill; years in the first line."""
    first, *rest = need.required
    lines = [
        "Requirements:",
        f"- At least {need.years} years of {first}",
        *(f"- {skill}" for skill in rest),
        "",
        "Nice to have:",
        *(f"- {skill}" for skill in need.preferred),
    ]
    return "\n".join(lines), True


def emoji(need: Need) -> tuple[str, bool]:
    """Emoji headings and emoji bullets."""
    lines = [
        "✅ Must-haves",
        *(f"• {skill}" for skill in need.required),
        "",
        "✨ Bonus points",
        *(f"• {skill}" for skill in need.preferred),
    ]
    return "\n".join(lines), False


def table(need: Need) -> tuple[str, bool]:
    """A markdown table with the importance in a column."""
    rows = [(s, "Required") for s in need.required]
    rows += [(s, "Nice to have") for s in need.preferred]
    lines = ["| Skill | Level |", "|---|---|"]
    lines += [f"| {skill} | {level} |" for skill, level in rows]
    return "\n".join(lines), False


def prose(need: Need) -> tuple[str, bool]:
    """Sentences that talk to the reader."""
    first, *rest = need.required
    text = (
        f"You have worked with {first} for at least {need.years} years and "
        f"you know {join(tuple(rest))}. "
        f"Experience with {join(need.preferred)} would be a plus."
    )
    return text, True


def labels(need: Need) -> tuple[str, bool]:
    """Label lines: a label, a colon and the skills."""
    half = len(need.required) // 2
    lines = [
        f"Core: {', '.join(need.required[:half])}",
        f"Tools: {', '.join(need.required[half:])}",
        f"Bonus: {', '.join(need.preferred)}",
    ]
    return "\n".join(lines), False


def inline(need: Need) -> tuple[str, bool]:
    """One line with both importances."""
    text = (
        f"Required: {join(need.required)}. Preferred: {join(need.preferred)}."
    )
    return text, False


def stack(need: Need) -> tuple[str, bool]:
    """A tech stack line; the preferred ones are marked in brackets."""
    text = "Tech stack: " + " · ".join(need.required)
    text += "\nAlso nice to know: " + " · ".join(need.preferred)
    return text, False


def narrative(need: Need) -> tuple[str, bool]:
    """Headings that speak to the reader and a sentence for each skill."""
    lines = ["What you bring"]
    lines += [f"- Hands-on experience with {s}" for s in need.required]
    lines += ["", "What would be great"]
    lines += [f"- Familiarity with {s}" for s in need.preferred]
    return "\n".join(lines), False


def turkish(need: Need) -> tuple[str, bool]:
    """Turkish headings and bullets."""
    first, *rest = need.required
    lines = [
        "Aranan nitelikler:",
        f"- En az {need.years} yıl {first} deneyimi",
        *(f"- {skill} bilgisi" for skill in rest),
        "",
        "Tercih sebebi:",
        *(f"- {skill}" for skill in need.preferred),
    ]
    return "\n".join(lines), True


def bold(need: Need) -> tuple[str, bool]:
    """Markdown bold labels with numbered skills."""
    lines = ["**Required**"]
    lines += [f"{i}. {s}" for i, s in enumerate(need.required, 1)]
    lines += ["", "**Preferred**"]
    lines += [f"{i}. {s}" for i, s in enumerate(need.preferred, 1)]
    return "\n".join(lines), False


def mentioned(need: Need) -> tuple[str, bool]:
    """A second list after the requirements that is marked neither way.

    Found in a posting on 2026-12-08: the model read the first list and
    nothing after it. The second list counts as preferred.
    """
    first, *rest = need.required
    lines = [
        "## Requirements",
        "",
        f"- At least {need.years} years of {first}",
        *(f"- Good knowledge of {skill}" for skill in rest),
        "",
        "## Also mentioned (not labeled as required or optional)",
        "",
        *(f"- {skill} or similar tools." for skill in need.preferred),
        "",
        "## Benefits",
    ]
    return "\n".join(lines), True


LAYOUTS: dict[str, Callable[[Need], tuple[str, bool]]] = {
    "bullets": bullets,
    "emoji": emoji,
    "table": table,
    "prose": prose,
    "labels": labels,
    "inline": inline,
    "stack": stack,
    "narrative": narrative,
    "turkish": turkish,
    "bold": bold,
    "mentioned": mentioned,
}


def expected(need: Need, with_years: bool) -> list[postings.Expected]:
    """The list a reader takes from a posting made from the need."""
    items = [
        postings.Expected(
            skill=skill,
            importance="required",
            min_years=need.years if with_years and i == 0 else None,
        )
        for i, skill in enumerate(need.required)
    ]
    items += [
        postings.Expected(skill=skill, importance="preferred")
        for skill in need.preferred
    ]
    return items


def build() -> list[tuple[str, postings.PostingExample]]:
    """Make every need in every layout, as (layout, example) pairs."""
    made = []
    for number, need in enumerate(NEEDS, 1):
        for name, layout in LAYOUTS.items():
            body, with_years = layout(need)
            language = "tr" if name == "turkish" else "en"
            made.append(
                (
                    name,
                    postings.PostingExample(
                        id=f"style-{number}-{name}",
                        language=language,
                        status="labeled",
                        labeled_by="generator",
                        notes=f"The need of {need.title} in layout {name}.",
                        text=frame(need, body),
                        expected=expected(need, with_years),
                    ),
                )
            )
    return made


def report(
    outcomes: list[tuple[str, run_extraction.Outcome]],
) -> list[str]:
    """Write one line for each layout and the total."""
    lines = ["layout      n  precision recall  importance years"]
    names = list(dict.fromkeys(name for name, _ in outcomes))
    recalls = []
    for name in names:
        rows = [o for n, o in outcomes if n == name]
        tp = sum(o.matched for o in rows)
        predicted = sum(o.predicted for o in rows)
        gold = sum(o.expected for o in rows)
        recall = run_extraction.ratio(tp, gold)
        recalls.append(recall)
        precision = run_extraction.ratio(tp, predicted)
        importance = run_extraction.ratio(
            sum(o.importance_right for o in rows), tp
        )
        years = run_extraction.ratio(sum(o.years_right for o in rows), tp)
        lines.append(
            f"{name:11} {len(rows):2}  {precision:9.3f} {recall:6.3f}  "
            f"{importance:10.3f} {years:5.3f}"
        )
    lines.append(
        f"worst layout recall {min(recalls):.3f}, "
        f"mean {statistics.mean(recalls):.3f}"
    )
    return lines


def main(argv: list[str] | None = None) -> int:
    """Run the extraction on every layout and print the table."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("--repeat", type=int, default=1)
    cli.add_argument(
        "--history", type=Path, default=measure_history.HISTORY_PATH
    )
    args = cli.parse_args(argv)
    outcomes = []
    made = build()
    total = len(made) * args.repeat
    started = time.monotonic()
    for name, example in made:
        for _ in range(args.repeat):
            model_busy.wait_while_busy()
            result = job_posting.extract(example.text)
            outcomes.append((name, run_extraction.match(result, example)))
            progress.show("layouts", len(outcomes), total, started)
    print("\n".join(report(outcomes)))
    measure_history.append(
        measure_history.summarize("layouts", outcomes, args.repeat),
        args.history,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
