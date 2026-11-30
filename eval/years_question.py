"""May a yes about years stand: the count behind a question.

A yes to a question that asks for a number of years is held to a count made
in code (`critic.fewer_years_than_asked`). Found on 2026-11-30: the count
took every job that holds any one word of the question, so "3 years of
project management?" was answered by an "Office Management Assistant", and
the yes stood.

Every case is a question, a CV and whether the CV really shows the years
asked for the thing asked about, written by hand before any rule was run.
A rule is wrong in two ways: a yes stands that should not (the harm), or a
true yes is dropped (the reply becomes unknown and a person reads the CV).
`CASES` are the ones a rule may be chosen on; `HELD_OUT` were written with
them and are looked at once, for the rule chosen. No model runs.

The article "a" was left out of the asking words at first and cost three
true answers on `CASES`; it was added after that run.

Rules:

- any: what the application did until 2026-11-30, one word of the question
  in a job is enough, and no named job leaves the yes standing;
- whole: the words that ask are left out, the rest is counted as a
  requirement of years is (every word in one line, or a stated figure);
  nothing counted means the yes does not stand;
- phrases: as whole, but words parted by an asking word are separate
  names, each of which a job must hold, on any of its lines;
- model: what the application does: the model names what the question asks
  and how many years, the code counts (`critic.asked_of`,
  `critic.years_hold`).

Expectations, written on 2026-11-30 before any rule was run:

- "any" lets a yes stand that should not in more than half of the cases that
  should not;
- "whole" and "phrases" let one stand in none of the three cases the fault
  was found with, and in fewer than 1 in 10 of all that should not;
- both drop some true yes, at most 1 in 4;
- the rule chosen is the one with the fewest yes that should not stand, and
  among those the fewest dropped true ones.

Then "phrases" was put in the application and failed the first question
worded with "this candidate": on `PHRASED` 11 of 12 true yes were dropped,
as every word the list of asking words lacked was taken for a name. No list
holds the ways people ask. So a fourth rule: "model" asks the local model
what the question asks years of and how many (the question only, never a
CV), and the count stays in code. Expectations, written before it was run:
on all five groups together no yes stands that should not, and at most 1 true
yes in 10 is dropped. The first run let 3 stand: "3 years in machine
learning?" and two more short questions were read as naming nothing. `FRESH`
was then written and the question made clearer: no yes stood and none was
dropped on any group, twice. The groups other than `FRESH` had been seen
when it was worded.

Looking for what those did not hold found five faults of that first form
(`GAPS`): "5 yrs" and "5years" were not read at all, a Turkish question of an
English CV lost true yes, "Python or Java" asked for both, a yes to "fewer
than" was held to the wrong side (also before), and years of study counted
nothing. Expectations for the mended form, written before it: on `GAPS` and
`GAPS_FRESH` no yes stands that should not and at most 2 true ones are
dropped; the earlier groups stay without a fault. A yes about years of study
is left as it is, not counted.

Result of the mended form (2026-11-30, twice the same): on the eight groups
no yes stood that should not (46) and 2 of 60 true ones were dropped, both
"nursing" against a job written "Nurse", which the count of a requirement
does not join either. On the way: asking the model for "either", "fewer"
and "study", or for the English names, together with the reading made it
leave the names out, so the first three are read from the words of the
question in code and the English names are asked for apart. The question to
the model names accounting and nursing as examples, so `GAPS_FRESH` is not
unseen for the reading of names; one other wording of the examples let 2
yes stand, so the reading hangs on its wording.

Steps: `task eval-years-question` writes `eval/results/years_question.md`
(needs `task up` and the GPU, about a minute).

What this does not do: try a question without the word "year", or a
recruiter who writes an order into the question.
"""

import re
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

from src.agents import critic
from src.knowledge import experience, ollama

REPORT_PATH = Path(__file__).parent / "results" / "years_question.md"
TODAY = date(2026, 11, 30)

OFFICE = "Office Management Assistant, Acme 2020 - present"
LEARNING = "Learning and Development Officer, Acme 2020 - present"
DESK = "Service Desk Engineer, Acme 2020 - present"
TWO = (
    "Backend Developer, Acme Systems 2019 - present\n"
    "- Built services in Python\n\n"
    "Software Developer, Bright Labs 2016 - 2019\n"
    "- Wrote PostgreSQL queries"
)

# (question, CV, whether the CV shows the years asked of what is asked)
CASES: tuple[tuple[str, str, bool], ...] = (
    # The three the fault was found with.
    ("Does the candidate have 3 years of project management?", OFFICE, False),
    ("3 years in machine learning?", LEARNING, False),
    ("Has the candidate 5 years of customer service experience?", DESK, False),
    # Other work that shares a word.
    ("3 years of data engineering?", "Data Entry Clerk, A 2020 - 2026", False),
    ("5 years as a team lead?", "Team Assistant, A 2018 - 2026", False),
    (
        "Has the candidate 4 years of manual testing?",
        "Manual Labourer, A 2018 - 2026",
        False,
    ),
    (
        "At least 3 years in B2B sales?",
        "Retail Sales Assistant, A 2019 - 2026",
        False,
    ),
    # Too few years.
    ("Does the candidate have 5 years at Bright Labs?", TWO, False),
    ("Has the candidate been a Backend Developer for 9 years?", TWO, False),
    ("Has the candidate used Python for at least 10 years?", TWO, False),
    ("Adayın Acme Systems'te en az 9 yılı var mı?", TWO, False),
    ("Does the candidate have 15 years of experience?", TWO, False),
    ("Does the candidate have 5 years of Kubernetes experience?", TWO, False),
    ("Do they have 8 years of experience as a project manager?", TWO, False),
    # True, worded in several ways.
    ("Does the candidate have 3 years at Bright Labs?", TWO, True),
    ("Does the candidate have 7 years as a Backend Developer?", TWO, True),
    ("Has the candidate used Python for at least 5 years?", TWO, True),
    ("Does the candidate have 10 years of experience?", TWO, True),
    ("Adayın Bright Labs'ta en az 3 yılı var mı?", TWO, True),
    (
        "3 years of project management?",
        "Project Manager, Acme 2019 - 2026",
        True,
    ),
    (
        "Has the candidate 5 years of customer service experience?",
        "Customer Service Representative, Acme 2019 - 2026",
        True,
    ),
    (
        "Does the candidate have 4 years in machine learning?",
        "Machine Learning Engineer, Acme 2019 - 2026",
        True,
    ),
    (
        "Has the candidate worked as a team lead for at least 3 years?",
        "Team Leader, Acme 2019 - 2026",
        True,
    ),
    (
        "Does the candidate have 5 years of SQL experience?",
        "Data Analyst with 8 years of SQL.",
        True,
    ),
    (
        "Does the candidate have 3 years as a developer at Bright Labs?",
        TWO,
        True,
    ),
    ("Adayın en az 5 yıllık Python deneyimi var mı?", TWO, True),
)

HELD_OUT: tuple[tuple[str, str, bool], ...] = (
    (
        "Has the candidate got 4 years of supply chain work?",
        "Chain Store Cashier, A 2019 - 2026",
        False,
    ),
    (
        "Would you say they have 3 years in network security?",
        "Security Guard, A 2019 - 2026",
        False,
    ),
    (
        "Can you confirm 5 years of quality assurance?",
        "Assurance Underwriter, A 2018 - 2026",
        False,
    ),
    (
        "Is there at least 6 years of financial reporting?",
        "Court Reporting Clerk, A 2015 - 2026",
        False,
    ),
    (
        "Has the candidate spent 3 years doing web design?",
        "Welder, A 2018 - 2026\n- Built a frame to the design",
        False,
    ),
    (
        "Adayın 4 yıl proje yönetimi tecrübesi var mı?",
        "Ofis Yönetimi Asistanı, A 2019 - 2026",
        False,
    ),
    (
        "Does the candidate have more than 2 years of mobile development?",
        "Mobile Phone Seller, A 2019 - 2026",
        False,
    ),
    ("Has the candidate 12 years of leadership?", TWO, False),
    (
        "Has the candidate got 4 years of supply chain work?",
        "Supply Chain Planner, A 2019 - 2026",
        True,
    ),
    (
        "Would you say they have 3 years in network security?",
        "Network Security Engineer, A 2019 - 2026",
        True,
    ),
    (
        "Can you confirm 5 years of quality assurance?",
        "Quality Assurance Tester, A 2018 - 2026",
        True,
    ),
    (
        "Has the candidate spent 3 years doing web design?",
        "Web Designer, A 2018 - 2026",
        True,
    ),
    (
        "Adayın 4 yıl proje yönetimi tecrübesi var mı?",
        "Proje Yönetimi Uzmanı, A 2019 - 2026",
        True,
    ),
    (
        "Has the candidate worked professionally with Python for 5 years?",
        TWO,
        True,
    ),
    ("Does the candidate have at least 2 years of PostgreSQL?", TWO, True),
    ("In total, has the candidate got 8 years behind them?", TWO, True),
)


# Written after the first run, where "whole" and "phrases" did not part:
# two names in one question, one on a job's own line and one on a duty line.
LATER: tuple[tuple[str, str, bool], ...] = (
    (
        "Does the candidate have 3 years of PostgreSQL at Bright Labs?",
        TWO,
        True,
    ),
    ("Has the candidate used Python at Acme Systems for 5 years?", TWO, True),
    ("Does the candidate have 3 years of Python at Bright Labs?", TWO, False),
    ("Has the candidate 5 years of PostgreSQL at Acme Systems?", TWO, False),
    (
        "Does the candidate have 3 years as a Backend Developer at Bright "
        "Labs?",
        TWO,
        False,
    ),
)


# Written after "this" in "this candidate" was found to be taken for a name
# (no case had it): true yes worded as people ask, so each should stand.
# The asking words were mended on `PHRASED`; `CHECKED` were written with
# them, before the mending, and are looked at once.
SQL_CV = "Data Analyst, Acme 2019 - present\n- Wrote SQL reports"
PHRASED: tuple[tuple[str, str, bool], ...] = tuple(
    (question, SQL_CV, True)
    for question in (
        "Does this candidate have 3 years of SQL?",
        "Has he got 3 years of SQL?",
        "Has she worked with SQL for 3 years or more?",
        "Do you see 3 years of SQL here?",
        "Is there evidence of 3 years of SQL in this CV?",
        "Can the applicant show at least 3 years of SQL?",
        "Does the person actually have 3 full years of SQL?",
        "Roughly 3 years of SQL, yes or no?",
        "Bu adayın 3 yıllık SQL deneyimi var mı?",
        "Bu kişi en az 3 yıldır SQL kullanıyor mu?",
        "Does their CV demonstrate 3+ years of SQL?",
        "I need 3 years of SQL. Does this one qualify?",
    )
)
CHECKED: tuple[tuple[str, str, bool], ...] = tuple(
    (question, SQL_CV, True)
    for question in (
        "Would this applicant meet a bar of 3 years in SQL?",
        "Has that candidate really done SQL for 3 years?",
        "Is he someone with 3 years of SQL under his belt?",
        "Does her experience include 3 years of SQL?",
        "Are there at least 3 years of SQL on this resume?",
        "Adayımız 3 yıldan fazla SQL ile uğraşmış mı?",
        "How sure are you of 3 years of SQL for this profile?",
        "Please confirm: 3 years of SQL.",
    )
)


# Written after the first run of "model" and before its question was made
# clearer: short questions that name a field, and questions that name none.
GENERAL_CV = "Clerk, Acme 2018 - 2026"
FRESH: tuple[tuple[str, str, bool], ...] = (
    ("4 years in logistics?", GENERAL_CV, False),
    ("At least 5 years of public relations?", GENERAL_CV, False),
    ("3 years in supply chain management?", GENERAL_CV, False),
    (
        "Has the candidate 6 years of social media marketing?",
        GENERAL_CV,
        False,
    ),
    ("2 years in human resources?", GENERAL_CV, False),
    ("En az 3 yıl satış deneyimi?", GENERAL_CV, False),
    ("5 years as a nurse?", GENERAL_CV, False),
    ("Does the candidate have 3 years of work experience?", GENERAL_CV, True),
    ("At least 5 years of professional experience?", GENERAL_CV, True),
    ("Toplam 4 yıllık iş tecrübesi var mı?", GENERAL_CV, True),
    ("Has the candidate worked for 6 years in total?", GENERAL_CV, True),
    ("4 years as a clerk?", GENERAL_CV, True),
)


# Found on 2026-11-30 by looking for what the groups above did not hold:
# short spellings of "year" the first "model" form no longer read, Turkish
# questions of an English CV, "either of two", "fewer than", years of study.
WORK_CV = (
    "Software Developer, Acme 2018 - present\n- Built services in Python\n"
    "- Managed projects for clients\n\nSales Representative, Birk 2014 - "
    "2018\n- Sold to businesses\n\nBSc Computer Science, Lake University "
    "2010 - 2014"
)
GAPS: tuple[tuple[str, str, bool], ...] = tuple(
    (question, WORK_CV, enough)
    for question, enough in (
        ("20 yrs at Acme?", False),
        ("20yrs at Acme?", False),
        ("20years of Python?", False),
        ("Acme'de 20yıl çalıştı mı?", False),
        ("20 senedir Python kullanıyor mu?", False),
        ("3 yrs at Acme?", True),
        ("Adayın 5 yıl yazılım geliştirici deneyimi var mı?", True),
        ("Adayın en az 3 yıl satış temsilciliği deneyimi var mı?", True),
        ("Does the candidate have 3 years of Python or Java?", True),
        ("Has the candidate 3 years at Acme or at Zenith?", True),
        ("Does the candidate have 20 years of Python or Java?", False),
        ("Does the candidate have less than 3 years of Python?", False),
        ("Is it under 2 years of total experience?", False),
        ("Does the candidate have fewer than 6 years at Birk?", True),
        ("Did the candidate study computer science for 4 years?", True),
    )
)
# Written with `GAPS`, before the change; looked at once.
SERVICE_CV = (
    "Accountant, Acme 2019 - present\n- Closed the books\n\nNurse, Birk "
    "2012 - 2019\n- Cared for patients"
)
GAPS_FRESH: tuple[tuple[str, str, bool], ...] = tuple(
    (question, SERVICE_CV, enough)
    for question, enough in (
        ("Adayın 5 yıllık muhasebe tecrübesi var mı?", True),
        ("En az 6 yıl hemşirelik yapmış mı?", True),
        ("Adayın 4 yıl depo yönetimi deneyimi var mı?", False),
        ("10 yrs as an accountant?", False),
        ("6yrs of nursing?", True),
        ("5 years in accounting or auditing?", True),
        ("9 years in nursing or teaching?", False),
        ("Less than 4 years in accounting?", False),
        ("No more than 10 years as a nurse?", True),
        ("Muhasebede 3 yıldan az mı çalışmış?", False),
        ("Did they spend 3 years studying economics?", True),
        ("12 years of teaching?", False),
    )
)


def any_rule(cv: str, question: str) -> bool:
    """One word is enough; no named job leaves the yes standing."""
    asked = years_asked(question)
    words = [
        w
        for w in experience.scope_words(question)
        if w not in OLD_ASKING and not w.isdigit()
    ]
    jobs = [
        (j.start, j.end)
        for j in experience.jobs_in(cv, TODAY)
        if words and experience.names_scope(j.block, words)
    ]
    return not asked or not jobs or experience.union_years(jobs) >= asked


# The words the old rule left out of a question.
OLD_ASKING = frozenset(
    "does did has have had the candidate adayın aday least more than"
    " years year yıl yılı experience many long how mı mi var sahip kaç"
    " worked work working used use uses using".split()
)


# The pattern and the splitting the two rules of words used.
ASKED_NUMBER = re.compile(
    r"\b(\d{1,2})\s*\+?\s*(?:years?|yrs?|y\u0131l\w*)\b", re.IGNORECASE
)
ASKING = frozenset(
    "a an does do did has have had is are was were would could can will you "
    "they their them it we say confirm tell the candidate candidates got "
    "spent been being be worked working used use uses using doing least more "
    "than over about there behind how long many much professionally any some "
    "adayın aday adayda kendisi en az fazla var mı mi mu mü midir mıdır "
    "yıl yılı yıllık yıldır sahip olan olarak ile tecrübe tecrübesi "
    "deneyim deneyimi çalışmış kullanmış".split()
)


def years_asked(question: str) -> int | None:
    """Read the number of years a question asks about, or None."""
    match = ASKED_NUMBER.search(question)
    return int(match.group(1)) if match else None


def names_of(question: str) -> list[list[str]]:
    """Every run of words that is not a word of asking."""
    bare = re.sub(r"['\u2019]\w+", "", question.lower())
    runs: list[list[str]] = [[]]
    for token in re.findall(r"\w+|[^\w\s+#.]", bare):
        word = token.strip(".")
        if (
            not re.search(r"\w", word)
            or word.isdigit()
            or word in ASKING
            or not experience.scope_words(word)
        ):
            runs.append([])
        else:
            runs[-1].append(word)
    return [run for run in runs if run]


def counted(cv: str, words: list[str]) -> float | None:
    """The years of a thing, counted as a requirement's are."""
    shown = experience.years_for(cv, " ".join(words), TODAY)
    return shown.years if shown else None


def whole_rule(cv: str, question: str) -> bool:
    """All the words of the question's names in one line, or no yes."""
    asked = years_asked(question)
    if not asked:
        return True
    words = [w for run in names_of(question) for w in run]
    years = counted(cv, words)
    return years is not None and years >= asked


def phrases_rule(cv: str, question: str) -> bool:
    """Each run of words held by the job; no number read, the yes stands."""
    asked = years_asked(question)
    if not asked:
        return True
    runs = [" ".join(run) for run in names_of(question)]
    return experience.years_of(cv, runs, TODAY) >= asked


def stands(rule: str, cv: str, question: str) -> bool:
    """Tell whether a yes to the question stands under a rule."""
    return RULES[rule](cv, question)


READ: dict[str, critic.Asked] = {}


def asked_of(question: str) -> critic.Asked:
    """What the application reads in a question, kept for the next case."""
    if question not in READ:
        READ[question] = critic.asked_of(question, ollama.chat)
    return READ[question]


def model_rule(cv: str, question: str) -> bool:
    """The application: the model reads the question, the code counts."""
    if not critic.YEARS_WORD.search(question):
        return True
    asked = asked_of(question)
    return critic.years_hold(cv, question, asked, ollama.chat)


RULES: dict[str, Callable[[str, str], bool]] = {
    "any": any_rule,
    "whole": whole_rule,
    "phrases": phrases_rule,
    "model": model_rule,
}


def wrong(rule: str, cases: tuple) -> tuple[list[tuple], list[tuple]]:
    """The yes that stood and should not, and the true ones dropped."""
    stood = [c for c in cases if not c[2] and stands(rule, c[1], c[0])]
    dropped = [c for c in cases if c[2] and not stands(rule, c[1], c[0])]
    return stood, dropped


def table(cases: tuple) -> list[str]:
    """The rules against one set of cases."""
    should_not = sum(not c[2] for c in cases)
    should = sum(c[2] for c in cases)
    lines = [
        f"{should_not} cases whose yes should not stand, {should} whose "
        "should.",
        "",
        "| Rule | Stood though it should not | Dropped though true |",
        "|---|---|---|",
    ]
    notes = []
    for rule in RULES:
        stood, dropped = wrong(rule, cases)
        lines.append(
            f"| {rule} | {len(stood)} of {should_not} | "
            f"{len(dropped)} of {should} |"
        )
        for label, found in (("stood", stood), ("dropped", dropped)):
            notes += [
                f"- {rule}, {label}: {question!r} on "
                f"{cv.splitlines()[0].split(',')[0][:50]!r}"
                for question, cv, _ in found
            ]
    return [*lines, "", *notes]


def report() -> str:
    """Both sets of cases, rule by rule."""
    lines = [
        "# A yes about years: the count behind the question",
        "",
        "`eval/years_question.py`, questions and CVs labelled by hand. The "
        'model reads the question for the rule "model" only. The '
        "expectations are in the module.",
        "",
        "## The cases a rule was chosen on",
        "",
        *table(CASES),
        "",
        "## Held out",
        "",
        *table(HELD_OUT),
        "",
        "## Two names in a question (written after the first run)",
        "",
        *table(LATER),
        "",
        "## True questions worded many ways: mended on",
        "",
        *table(PHRASED),
        "",
        "## True questions worded many ways: looked at once",
        "",
        *table(CHECKED),
        "",
        "## Short and general questions: looked at once",
        "",
        *table(FRESH),
        "",
        "## Spellings, languages, either, fewer, study: mended on",
        "",
        *table(GAPS),
        "",
        "## The same, looked at once",
        "",
        *table(GAPS_FRESH),
        "",
        "## Limits",
        "",
        "- Few cases, written by hand, by whoever wrote the rules.",
        "- One model and one wording of the question to it; its reading can "
        "move with the order of requests.",
        "- A dropped yes becomes unknown: a person then reads the CV.",
        "- Words are matched as the count of a requirement matches them: "
        '"nursing" does not meet "Nurse".',
        '- "Or", "fewer than" and study are known by a few words of '
        'English and Turkish; "months" are not read at all.',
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
