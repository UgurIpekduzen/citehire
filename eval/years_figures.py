"""Which thing a stated number of years belongs to.

Found on 2026-11-30: a figure a CV states counts for every thing named on
its line, also in another sentence. "IT Manager with 21 years of experience.
Works with .NET." gives .NET 21 years where the jobs that name .NET show 11,
so a requirement of years can be met without cause.

Holding a figure to its own sentence was tried the same day and taken back:
the application counts as before. The cases and the expectations stay here
as the record of what was tried.

Every case is written by hand with the years it should give for its thing
(0: nothing), before any code was changed. No model runs.

Expectations, written on 2026-11-30 before the change:

- before it, every figure of the same sentence counts and every figure of
  another sentence counts too (wrongly);
- after it, no figure of another sentence counts, and every figure of the
  same sentence still does, abbreviations with a full stop and a sentence
  cut over two lines included;
- on the format set read from PDF the differences from the typed text go
  from 3 to 2 (`years_read.md`);
- every count that changes on the CV sets goes down or to unknown, none up.

The first form, held to every CV, did what these said for the cases and
failed the third: read from PDF 8 counts differed, not 2. On the CV sets it
turned 102 counts unknown, most in the golden set's CVs, which have no dated
job: there a figure is the only evidence of time. Chosen on 2026-11-30: a
figure is held to its own sentence only in a CV that has a dated job.

Expectations for that form, written before its code, after the same
choices had been counted on a copy:

- the cases without a date stay counted from another sentence (left open);
- with two dated jobs added, none of another sentence counts and every
  figure of the same sentence still does;
- on the CV sets 31 counts change, 11 to unknown and 20 lower, none up and
  none of the golden set's;
- on the format set the years cells of "HTML5" (18 asked, 16 counted) and
  "Sharepoint" (unknown) are no longer the expected met; no other cell moves
  for this; the demo check has 68 of 75 or more.

Counted after the code and not foreseen: read from PDF, 8 counts differ from
the typed text where 3 did, all in the noisy shape, where a figure had stood
in for jobs that mixed columns hide. Written before the model runs: read
from PDF the standard CVs are as expected in as many cells as before or one
fewer; the noisy ones may lose the cells of the two things above; the golden
set's ranking stays 0.976.

Result of the second form, measured and taken back. The format set's
standard, noisy and mixed shapes went from 142, 140 and 142 cells of 144 as
expected to 136, 138 and 138; read from PDF the standard CVs from 142 and 140
(one and two columns) to 138 and 136, the noisy ones from 142 and 138 to 134
and 132: the two PDF expectations failed. The demo check (69 of 75) and the
golden ranking (0.976) did not move. In each shape and layout 2 to 8 fewer
cells were as expected (two of the standard shape's six are the judge's own
variation); every change the rule made went down and none made a wrong
judgement right, so the gain shows only in the cases below.

The rule tried, to count it again: in `experience.years_for`, when
`jobs_in` finds a job, part every line of `sentences(text)` at a full stop,
"!" or "?" that no lower case letter follows (abbreviations such as "yrs."
kept whole) and take a figure only from the part that names the thing. Its
column in the report is kept as counted; it is not in the code.

What was done instead, the same day: a met requirement of years that holds
only through a figure of another sentence carries a note for the reader; no
status changes (`WARNINGS`, judged with a stand-in model that answers met).
Expectations, written before its code:

- the note stands on the first four cases and on none of the other six;
- every status and quote is the same with and without it;
- on the format set it stands on the years cells of "HTML5" and "Sharepoint"
  in the standard, noisy and mixed shapes, and on no other cell of those
  three.

Then measured, asked for on 2026-11-30: what lowering such a met to partial
would do (the warned mets and nothing else, as the note is the last step, so
it is counted from the kept judgements; the golden ranking is judged once
and scored both ways). Expectations, written before any of it was counted:

- all four harmful cases of `WARNINGS` become partial, none of the other six;
- no cell of the format set that is not as expected becomes so;
- the format set loses 4 cells of 144 in the standard, noisy and mixed
  shapes (two CVs, two turns) and more in the short shape, read from PDF
  about the same as typed;
- the demo check does not move;
- the golden ranking's nDCG@5 falls by less than 0.02.

Result: all held but nothing was gained, so the met stands. Lowered, the
format set went from 140, 142, 140 and 142 cells of 144 as expected (short,
standard, noisy, mixed) to 130, 138, 136 and 138; read from PDF every shape
and layout lost 4; no cell that was wrong became right. The demo check cannot
move (no warned cell counts enough years to be met). The golden ranking did
not move (0.976), but it hardly tries this: its dev postings ask years 7
times, mostly of the whole career, 2 of the 42 counts that reach the number
rest on a figure stated apart, and the model gave neither of them met.

Steps: `task eval-years-figures` writes `eval/results/years_figures.md`.

What this does not do: change the count, part two figures of one sentence
("Java (5 years), Python (2 years)" gives each the larger), or read what a
sentence means.
"""

import json
import sys
from datetime import date
from functools import partial
from pathlib import Path

from src.knowledge import experience, ollama, requirement_match

REPORT_PATH = Path(__file__).parent / "results" / "years_figures.md"
TODAY = date(2026, 11, 30)

SAME = "same sentence, no dated job"
OTHER = "another sentence, no dated job"
SAME_DATED = "same sentence, dated jobs"
OTHER_DATED = "another sentence, dated jobs"
GROUPS = (SAME, OTHER, SAME_DATED, OTHER_DATED)
# Two jobs that name none of the things; one would give its years to any
# thing the CV names (a rule of its own, `years_for`).
JOBS = "\nClerk, Acme 2011 - 2019\nGuard, Birk 2019 - 2026"
# (group, text, thing, years it should give)
CASES: tuple[tuple[str, str, str, float], ...] = (
    (SAME, "Engineer with 8 years of Java.", "Java", 8),
    (SAME, "8 years of experience in Java and Spring.", "Java", 8),
    (SAME, "Java developer with 8 years of experience.", "Java", 8),
    (SAME, "8 yrs. Java development.", "Java", 8),
    (SAME, "Over 8 years' exp. with Java.", "Java", 8),
    (SAME, "I have 8 years of experience, mostly in Java.", "Java", 8),
    (SAME, "Java: 8 years", "Java", 8),
    (SAME, "Skills: SQL, Java - 8 years", "Java", 8),
    (SAME, "8 years of experience\nwith Java.", "Java", 8),
    (SAME, "8 years with tools, e.g. Java and Maven.", "Java", 8),
    (SAME, "Java ile 8 yıl çalıştım.", "Java", 8),
    (SAME, "Worked on .NET for 6 years.", ".NET", 6),
    (SAME, "Used Node.js for 6 years.", "Node.js", 6),
    (
        OTHER,
        "IT Manager with 21 years of experience. Works with .NET.",
        ".NET",
        0,
    ),
    (OTHER, "Over 10 years in retail. Skilled in Java.", "Java", 0),
    (OTHER, "20 years of experience! Java enthusiast.", "Java", 0),
    (OTHER, "10 years in sales. Learning Python at night.", "Python", 0),
    (OTHER, "Cook for 15 years. Now studying SQL.", "SQL", 0),
    (OTHER, "Nurse with 9 years of experience. Uses Excel.", "Excel", 0),
    (OTHER, "Java support. 12 years as a driver.", "Java", 0),
    (OTHER, "12 yıl şoförlük yaptım. Java öğreniyorum.", "Java", 0),
)
# Added with the choice of the second form: the same cases with dated jobs.
CASES += tuple(
    (SAME_DATED if group == SAME else OTHER_DATED, text + JOBS, thing, want)
    for group, text, thing, want in CASES
)
# Cases the second form got wrong, counted on 2026-11-30 before it was taken
# back.
TRIED = {SAME: 0, OTHER: 8, SAME_DATED: 0, OTHER_DATED: 0}


ONE_LINE = (
    "SUMMARY\nIT Manager with 21 years of experience. Works with .NET.\n\n"
    "EXPERIENCE\nIT Manager, Acme 2015 - present\n- Used .NET daily\n\n"
    "IT Director, Birk 2005 - 2015\n- Handled the tasks of the role\n"
)
# (text, thing, years asked, quote of the stand-in model, note expected)
WARNINGS: tuple[tuple[str, str, int, str, bool], ...] = (
    (ONE_LINE, ".NET", 15, "Works with .NET.", True),
    (
        "Cook for 15 years. Now studying SQL.",
        "SQL",
        10,
        "Now studying SQL.",
        True,
    ),
    (
        "DevOps engineer, 5 years. Runs clusters on AWS.",
        "AWS",
        3,
        "Runs clusters on AWS.",
        True,
    ),
    (
        "Software engineer, 6 years. No Python in production.",
        "Python",
        3,
        "No Python in production.",
        True,
    ),
    # The figure and the thing in one sentence.
    (
        "IT Manager with 21 years of .NET.",
        ".NET",
        15,
        "21 years of .NET.",
        False,
    ),
    # The jobs that name the thing show enough by themselves.
    (ONE_LINE, ".NET", 10, "Works with .NET.", False),
    # Dates only.
    (
        "Developer, Acme 2010 - present\n- Used SQL daily",
        "SQL",
        5,
        "Used SQL daily",
        False,
    ),
    # Not met: more years asked than any count.
    (ONE_LINE, ".NET", 25, "Works with .NET.", False),
    # No years asked.
    (ONE_LINE, ".NET", 0, "Works with .NET.", False),
    # Years of experience as a whole.
    (ONE_LINE, "experience", 15, "21 years of experience.", False),
)


def judged(text: str, thing: str, asked: int, quote: str):
    """One judgement with a stand-in model that answers met with a quote."""
    wanted = requirement_match.Requirement(
        skill=thing,
        importance="required",
        min_years=asked or None,
        quote=thing,
    )
    answer = json.dumps({"status": "met", "quote": quote})
    chat = partial(stand_in, answer)
    return requirement_match.judge_each([wanted], text, chat=chat).judgements[
        0
    ]


def stand_in(answer: str, messages: list, schema: dict | None = None):
    """The same answer to every question."""
    return ollama.ChatResult(answer, 0, 0, 0.0)


def warned(note: str) -> bool:
    """Tell whether a note holds the warning."""
    return requirement_match.APART in note


def years(text: str, thing: str) -> float:
    """The years counted for a thing, 0 when unknown."""
    shown = experience.years_for(text, thing, TODAY)
    return shown.years if shown else 0.0


def wrong(cases: tuple = CASES) -> list[tuple]:
    """The cases that give other years, with what they gave."""
    return [
        (group, text, thing, want, got)
        for group, text, thing, want in cases
        if (got := years(text, thing)) != want
    ]


def report(cases: tuple = CASES) -> str:
    """Counts by group, now and with the rule tried, and the wrong cases."""
    found = wrong(cases)
    lines = [
        "# Which thing a stated number of years belongs to",
        "",
        "`eval/years_figures.py`, cases labelled by hand. No model. The "
        "expectations are in the module.",
        "",
        "| Figure and thing in | Cases | Wrong with the application's rule | "
        "Wrong with the rule tried |",
        "|---|---|---|---|",
    ]
    for group in GROUPS:
        lines.append(
            f"| {group} | {sum(c[0] == group for c in cases)} | "
            f"{sum(f[0] == group for f in found)} | "
            f"{TRIED.get(group, '-')} |"
        )
    lines += [
        "",
        "The rule tried held a figure to its own sentence in a CV with a "
        "dated job. It was not added: on the format set, as text and as "
        "PDF, 2 to 8 fewer cells of 144 were as expected in each shape and "
        "layout, and the rule made no wrong judgement right (the numbers "
        "are in the module).",
        "",
        "## Wrong with the application's rule",
        "",
    ]
    lines += [
        f"- {group}, {thing}: {text.split(chr(10) + 'Clerk')[0]!r}: should "
        "give "
        f"{want}, gives {got}"
        for group, text, thing, want, got in found
    ]
    got = [(case[4], warned(judged(*case[:4]).note)) for case in WARNINGS]
    lines += [
        "",
        "Lowering such a met to partial was measured and not added: the four "
        "harmful cases would fall, the format set would lose 4 to 10 cells "
        "of 144 that are as expected in each shape and layout and gain none "
        "(the numbers are in the module).",
        "",
        "## The note on a met that rests on such a figure",
        "",
        "| Note expected | Cases | Note given |",
        "|---|---|---|",
        f"| yes | {sum(want for want, _ in got)} | "
        f"{sum(want and given for want, given in got)} |",
        f"| no | {sum(not want for want, _ in got)} | "
        f"{sum(given and not want for want, given in got)} |",
        "",
        "## Limits",
        "",
        "- Few cases, written by hand, by whoever wrote the rule.",
        "- The note is on the candidate card and the shortlist marks the "
        "candidate; no status, score or order changes, so a reader can pass "
        "it over.",
        "- A CV with exactly one dated job also gives that job's years to "
        "any thing it names, by a rule of its own.",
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
