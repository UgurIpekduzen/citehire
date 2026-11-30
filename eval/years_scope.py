"""Which jobs the years of a many-word thing should be counted from.

Found on 2026-11-30: `experience.years_for` counted a job when any one word
of the thing stood in it, so "project management" got the years of an
"Office Management Assistant" and "machine learning" those of a "Learning
and Development Officer". The model then added an unrelated quote and the
requirement was met.

This module holds jobs and things labelled by hand: whether the years of the
job should count for the thing. Each rule is held against the labels. The
labels were written on 2026-11-30 before any rule was run on them, and
marked as the cases the bug was found with, the things the sets and demo
postings ask years for, and ways a CV words the same work otherwise. No
model runs.

Rules:

- any: one word of the thing is enough (the rule that had the fault);
- all: every word of the thing stands somewhere in the job;
- line: every word stands in one line of the job;
- near: every word stands within a stretch of `NEAR` more words than the
  thing has, in one line;
- application: what `experience.names_whole` does since the same day: every
  word in one line, also matching with a common ending set aside ("Lead"
  and "Leader"). The ending was thought of after the first four were run on
  `CASES`, so `HELD_OUT`, written before the code was changed, tries it.

The first four compare words as the application did before; all take the
thing's words as it takes them now ("role" is not one).

Expectations, written before the first run:

- "any" counts every case that should not count among the first five;
- "all", "line" and "near" count none of those five;
- every stricter rule loses some case that should count, and "all" the
  fewest.

Steps: `task eval-years-scope` writes `eval/results/years_scope.md`.

What this does not do: read meaning. A rule of words cannot know that two
different phrases name one work; those cases are counted as what a rule
loses.
"""

import re
import sys
from collections.abc import Callable
from pathlib import Path

from src.knowledge import experience

REPORT_PATH = Path(__file__).parent / "results" / "years_scope.md"
# More words than the thing's own that "near" allows between its first and
# last.
NEAR = 2

# (thing, the job's line and the lines under it, whether it should count)
CASES: tuple[tuple[str, str, bool], ...] = (
    # The five the fault was shown with.
    ("project management", "Office Management Assistant, Acme", False),
    ("machine learning", "Learning and Development Officer, Acme", False),
    ("data engineering", "Data Entry Clerk, Acme", False),
    ("release process", "Process Engineer, Acme", False),
    ("customer service", "Service Desk Engineer, Acme", False),
    # Other work that shares one word.
    ("project management", "Project Accountant, Acme", False),
    ("B2B sales", "Retail Sales Assistant, Acme", False),
    ("manual testing", "Manual Labourer, Acme", False),
    ("team lead", "Team Assistant, Acme", False),
    ("support queue", "Software Support Technician, Acme", False),
    ("machine learning", "Machine Operator, Acme", False),
    (
        "customer service",
        "Sales Executive, Acme\n- Visited customers\n- Ran the car service",
        False,
    ),
    (
        "data engineering",
        "Mechanical Engineer, Acme\n- Drew parts\n- Filed test data",
        False,
    ),
    (
        "project management",
        "Developer, Acme\n- Joined a project\n- Used a package management "
        "tool",
        False,
    ),
    # The same work, worded as the thing is.
    ("project management", "Project Manager, Acme", True),
    ("machine learning", "Machine Learning Engineer, Acme", True),
    ("data engineering", "Data Engineer, Acme", True),
    ("customer service", "Customer Service Representative, Acme", True),
    ("manual testing", "Manual Test Engineer, Acme", True),
    ("Scrum Master", "Scrum Master, Acme", True),
    ("B2B sales", "B2B Sales Executive, Acme", True),
    ("team lead", "Team Leader, Acme", True),
    ("software development", "Software Developer, Acme", True),
    ("accounting", "Accountant, Acme", True),
    ("frontend", "Frontend Developer, Acme", True),
    ("Java", "Developer, Acme\n- Built services in Java", True),
    ("Spark", "Developer, Acme\n- Wrote PySpark jobs", True),
    (
        "project management",
        "Engineer, Acme\n- Managed projects for two clients",
        True,
    ),
    (
        "customer service",
        "Agent, Acme\n- Gave service to customers by phone",
        True,
    ),
    # The same work, worded another way.
    ("applied machine learning", "Machine Learning Engineer, Acme", True),
    ("analyst role", "Business Analyst, Acme", True),
    ("leading shift teams", "Shift Team Leader, Acme", True),
    ("Python development", "Developer, Acme\n- Wrote Python services", True),
    ("B2B sales", "Account Executive, Acme\n- Sold to businesses", True),
    (
        "project management",
        "Team Lead, Acme\n- Planned and managed the delivery of projects",
        True,
    ),
    (
        "data engineering",
        "Developer, Acme\n- Engineered pipelines for sales data",
        True,
    ),
    ("manual testing", "QA Analyst, Acme\n- Tested releases by hand", True),
)
FIRST_FIVE = 5

# Written on 2026-11-30 before the rule of the application was changed, with
# other things and other jobs than `CASES`: the rule was chosen on those, so
# these try it.
HELD_OUT: tuple[tuple[str, str, bool], ...] = (
    ("supply chain", "Chain Store Cashier, Acme", False),
    ("supply chain", "Supply Teacher, Acme", False),
    ("business intelligence", "Business Development Manager, Acme", False),
    ("network security", "Security Guard, Acme", False),
    ("network security", "Network Sales Agent, Acme", False),
    ("product design", "Product Demonstrator, Acme", False),
    ("quality assurance", "Assurance Underwriter, Acme", False),
    ("financial reporting", "Court Reporting Clerk, Acme", False),
    ("public relations", "Public Works Labourer, Acme", False),
    ("warehouse management", "Account Manager, Acme", False),
    ("mobile development", "Mobile Phone Seller, Acme", False),
    (
        "web design",
        "Welder, Acme\n- Built a frame to the design\n- Read web forums",
        False,
    ),
    (
        "supply chain",
        "Cook, Acme\n- Kept the kitchen in supply\n- Wore a chain apron",
        False,
    ),
    (
        "risk analysis",
        "Lab Technician, Acme\n- Ran analysis of water\n- Noted fire risk",
        False,
    ),
    ("supply chain", "Supply Chain Planner, Acme", True),
    ("business intelligence", "Business Intelligence Developer, Acme", True),
    ("network security", "Network Security Engineer, Acme", True),
    ("product design", "Product Designer, Acme", True),
    ("quality assurance", "Quality Assurance Tester, Acme", True),
    ("financial reporting", "Financial Reporting Analyst, Acme", True),
    ("warehouse management", "Warehouse Manager, Acme", True),
    ("web design", "Web Designer, Acme", True),
    ("backend engineering", "Backend Engineer, Acme", True),
    ("recruiting", "Recruiter, Acme", True),
    ("data analysis", "Data Analyst, Acme", True),
    ("teaching", "Teacher, Acme", True),
    ("Kubernetes", "Operator, Acme\n- Ran Kubernetes clusters", True),
    (
        "financial reporting",
        "Accountant, Acme\n- Prepared financial reports each month",
        True,
    ),
    (
        "risk analysis",
        "Analyst, Acme\n- Analysed credit risk for the board",
        True,
    ),
    (
        "mobile development",
        "Developer, Acme\n- Developed mobile apps in Swift",
        True,
    ),
)


def lines_of(job: str) -> list[list[str]]:
    """The words of each line of a job."""
    return [re.findall(r"\w+", x.lower()) for x in job.split("\n")]


def same_before(seen: str, word: str) -> bool:
    """How a word was compared before endings were set aside."""
    if seen == word or seen.rstrip("s") == word.rstrip("s"):
        return True
    if len(word) >= 3 and seen.endswith(word):
        return True
    shortest = min(len(seen), len(word))
    if shortest < 6:
        return False
    common = 0
    for a, b in zip(seen, word, strict=False):
        if a != b:
            break
        common += 1
    return common >= max(5, shortest - 3)


def holds(words: list[str], wanted: str) -> bool:
    """Tell whether one of the words is the wanted one or a near form."""
    return any(same_before(w, wanted) for w in words)


def application_rule(job: str, wanted: list[str]) -> bool:
    """The rule the application counts years with."""
    return experience.names_whole(job, wanted)


def any_rule(job: str, wanted: list[str]) -> bool:
    """One word of the thing is enough."""
    return any(holds(line, w) for line in lines_of(job) for w in wanted)


def all_rule(job: str, wanted: list[str]) -> bool:
    """Every word stands somewhere in the job."""
    every = [w for line in lines_of(job) for w in line]
    return all(holds(every, w) for w in wanted)


def line_rule(job: str, wanted: list[str]) -> bool:
    """Every word stands in one line of the job."""
    return any(all(holds(line, w) for w in wanted) for line in lines_of(job))


def near_rule(job: str, wanted: list[str]) -> bool:
    """Every word stands in one short stretch of a line."""
    size = len(wanted) + NEAR
    return any(
        all(holds(line[at : at + size], w) for w in wanted)
        for line in lines_of(job)
        for at in range(len(line))
    )


RULES: dict[str, Callable[[str, list[str]], bool]] = {
    "any": any_rule,
    "all": all_rule,
    "line": line_rule,
    "near": near_rule,
    "application": application_rule,
}


def counts(rule: str, thing: str, job: str) -> bool:
    """Tell whether a rule counts a job for a thing."""
    return RULES[rule](job, experience.scope_words(thing))


def table(cases: tuple[tuple[str, str, bool], ...]) -> list[str]:
    """The rules against the labels of one set of cases."""
    should = [c for c in cases if c[2]]
    should_not = [c for c in cases if not c[2]]
    lines = [
        f"{len(should_not)} cases that should not count, {len(should)} that "
        "should.",
        "",
        "| Rule | Counted though it should not | Not counted though it "
        "should |",
        "|---|---|---|",
    ]
    wrong = []
    for rule in RULES:
        false = [c for c in should_not if counts(rule, c[0], c[1])]
        missed = [c for c in should if not counts(rule, c[0], c[1])]
        lines.append(
            f"| {rule} | {len(false)} of {len(should_not)} | "
            f"{len(missed)} of {len(should)} |"
        )
        for label, found in (("counted", false), ("not counted", missed)):
            wrong += [
                f"- {rule}, {label}: {thing!r} for "
                f"{job.splitlines()[0].split(',')[0]!r}"
                for thing, job, _ in found
            ]
    return [*lines, "", "Cases a rule got wrong:", "", *wrong]


def report() -> str:
    """Both sets of cases, rule by rule."""
    lines = [
        "# Years of a many-word thing: which jobs count",
        "",
        "`eval/years_scope.py`, jobs and things labelled by hand. No model.",
        "",
        "## The cases the rule was chosen on",
        "",
        *table(CASES),
        "",
        "## Held out: written before the application was changed",
        "",
        *table(HELD_OUT),
        "",
        "## Limits",
        "",
        "- Cases written by hand, few; a rule of words reads no meaning.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    """Write the report."""
    text = report()
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
