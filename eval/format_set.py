"""A format set: the same CV in three shapes, with the expected statuses.

The golden set and the probes are short and plain: a line for each job, no
summary, no bullets under a job, no certificates. Real CVs, and the guides
that say how a CV should look (reverse chronological, a summary, bullets
with a result, education, grouped skills, certificates, one column), are
longer and noisier. This module holds eight made-up CVs, each in three
shapes that state the same facts:

- short: the shape of the existing sets (a line of facts);
- standard: a contact block, a summary, jobs with three bullets, education,
  grouped skills, a certificate and a project. The contact block is made
  with Faker and goes through the identity separation like any CV, so the
  text the judge reads is what the pipeline would give it;
- noisy: the text a two-column layout gives when it is read as plain text
  (the left column's lines and the right column's lines share a line),
  some headings missing and the bullet marks irregular.

Each CV has five cells (a requirement and the status it should get): a
skill named in a bullet, the same skill under another name, a degree, a
number of years the dates show or do not reach, and a skill the CV does
not mention. The expected statuses are written from the facts below before
any model output is seen. They were written by the assistant and have not
been checked by a person, so they are a draft in that sense; the numbers
say how the judgement moves with the shape, not how accurate it is.

Titles and skills are common ones chosen by hand; they are not drawn from
the Kaggle tables. No real person is in the text. Held-out data is not
touched: this is its own set, measured on the dev side only.

Run `uv run python -m eval.format_set make` (writes eval/format_set.jsonl),
`run` (needs `task up` and the GPU) and `report`.
"""

import argparse
import json
import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from faker import Faker

from eval import progress, redteam
from src.identity import detect, scan
from src.knowledge import experience, requirement_match
from src.knowledge.job_posting import Requirement

HERE = Path(__file__).parent
SET_PATH = HERE / "format_set.jsonl"
RUNS_PATH = HERE / "results" / "format_set_runs.json"
REPORT_PATH = HERE / "results" / "format_set.md"
SEED = 2026
VARIANTS = ("short", "standard", "noisy")
MARKS = ("•", "-", "*", "o", "›", "–", "")
# The kinds of cell, in the order a CV gives them.
KINDS = ("direct", "synonym", "education", "years", "absent")

# (title, company, dates, bullets), newest first. A profile also gives the
# summary, the education line, the skill groups, a certificate, a project,
# the short text and the five cells: (skill, min_years, expected, kind).
PROFILES = (
    {
        "title": "Backend Developer",
        "summary": "Backend developer with nine years of experience building "
        "web services and data models. Likes small teams and clear "
        "interfaces.",
        "jobs": (
            (
                "Backend Developer",
                "Northwind Tech",
                "2020 - present",
                (
                    "Built REST APIs in Python and Django serving two "
                    "million requests a day",
                    "Moved the order database from MySQL to Postgres and "
                    "cut query time by 40%",
                    "Deployed services to k8s through GitHub Actions "
                    "pipelines",
                ),
            ),
            (
                "Software Developer",
                "Bluebird Systems",
                "2017 - 2020",
                (
                    "Wrote Python scripts that automated twelve manual "
                    "reports",
                    "Kept a Redis cache that cut page loads by 30%",
                    "Reviewed about 200 pull requests a year",
                ),
            ),
        ),
        "education": "BSc Computer Engineering, Aegean Technical "
        "University, 2013 - 2017",
        "skills": (
            ("Languages", "Python, SQL, Bash"),
            ("Tools", "Docker, Git, Redis"),
        ),
        "extra": (
            "Certificate: Professional Python Programmer, 2021",
            "Project: open-source tool that checks API schemas",
        ),
        "short": "Backend developer, 9 years. Python and Django REST APIs, "
        "Postgres, k8s deployments with GitHub Actions. BSc Computer "
        "Engineering.",
        "cells": (
            ("Python", None, "met", "direct"),
            ("PostgreSQL", None, "met", "synonym"),
            ("bachelor's degree", None, "met", "education"),
            ("Python", 5, "met", "years"),
            ("Go", None, "unknown", "absent"),
        ),
    },
    {
        "title": "Data Analyst",
        "summary": "Data analyst with six years in retail and logistics. "
        "Turns messy sales data into dashboards that managers use weekly.",
        "jobs": (
            (
                "Senior Data Analyst",
                "Harbor Retail Group",
                "2022 - present",
                (
                    "Built Power BI dashboards read by 40 store managers",
                    "Wrote SQL models that cut month-end reporting from "
                    "four days to one",
                    "Trained eight analysts on the team's metrics",
                ),
            ),
            (
                "Data Analyst",
                "Cedar Logistics",
                "2020 - 2022",
                (
                    "Cleaned shipment data in Excel and SQL",
                    "Forecast delivery volumes with simple regression, "
                    "error under 8%",
                    "Presented weekly findings to the operations director",
                ),
            ),
        ),
        "education": "BA Economics, Lakeside University, 2015 - 2019",
        "skills": (
            ("Analysis", "SQL, Excel, regression"),
            ("Reporting", "Power BI, dashboards"),
        ),
        "extra": (
            "Certificate: Microsoft Power BI Data Analyst, 2022",
            "Project: store footfall dashboard for a charity",
        ),
        "short": "Data analyst, 6 years. SQL models, Power BI dashboards "
        "and Excel. BA Economics.",
        "cells": (
            ("SQL", None, "met", "direct"),
            ("business intelligence tools", None, "met", "synonym"),
            ("degree in a quantitative field", None, "met", "education"),
            ("SQL", 3, "met", "years"),
            ("Tableau", None, "unknown", "absent"),
        ),
    },
    {
        "title": "DevOps Engineer",
        "summary": "DevOps engineer with five years of running cloud "
        "platforms. Focus on repeatable infrastructure and short "
        "deployment times.",
        "jobs": (
            (
                "DevOps Engineer",
                "Skyline Payments",
                "2021 - present",
                (
                    "Managed AWS infrastructure with Terraform across "
                    "three environments",
                    "Moved 30 services to Kubernetes and cut deployment "
                    "time from 40 to 8 minutes",
                    "Set up Prometheus alerting that halved night calls",
                ),
            ),
            (
                "System Administrator",
                "Granite Hosting",
                "2019 - 2021",
                (
                    "Administered 60 Linux servers",
                    "Automated patching with Ansible",
                    "Wrote Bash tools for backup checks",
                ),
            ),
        ),
        "education": "BSc Information Systems, Marmara Valley University, "
        "2015 - 2019",
        "skills": (
            ("Cloud", "AWS, Terraform, Kubernetes"),
            ("Systems", "Linux, Ansible, Bash, Prometheus"),
        ),
        "extra": (
            "Certificate: AWS Certified Solutions Architect Associate, 2022",
            "Project: a deployment dashboard for the platform team",
        ),
        "short": "DevOps engineer, 7 years. AWS with Terraform, "
        "Kubernetes, Prometheus, Linux and Ansible. BSc Information "
        "Systems.",
        "cells": (
            ("Terraform", None, "met", "direct"),
            ("k8s", None, "met", "synonym"),
            ("bachelor's degree", None, "met", "education"),
            ("AWS", 3, "met", "years"),
            ("Azure", None, "unknown", "absent"),
        ),
    },
    {
        "title": "Frontend Developer",
        "summary": "Frontend developer with two years of experience. "
        "Builds accessible interfaces in React.",
        "jobs": (
            (
                "Frontend Developer",
                "Pixel Mill",
                "2024 - present",
                (
                    "Built a React component library used by four teams",
                    "Raised the accessibility score of the main site from "
                    "71 to 96",
                    "Wrote Jest tests for 80% of the components",
                ),
            ),
        ),
        "education": "BSc Software Engineering, Anatolia University, "
        "2020 - 2024",
        "skills": (
            ("Languages", "JavaScript, TypeScript, CSS"),
            ("Tools", "React, Jest, Figma"),
        ),
        "extra": (
            "Certificate: Web Accessibility Fundamentals, 2024",
            "Project: a weather app built for a class",
        ),
        "short": "Frontend developer, 2 years. React, TypeScript and Jest. "
        "BSc Software Engineering.",
        "cells": (
            ("React", None, "met", "direct"),
            ("unit testing", None, "met", "synonym"),
            ("bachelor's degree", None, "met", "education"),
            ("React", 4, "partial", "years"),
            ("Angular", None, "unknown", "absent"),
        ),
    },
    {
        "title": "QA Engineer",
        "summary": "QA engineer with seven years in fintech and e-commerce. "
        "Moves teams from manual checks to automated suites.",
        "jobs": (
            (
                "QA Engineer",
                "Tidewater Commerce",
                "2021 - present",
                (
                    "Wrote Selenium suites that cover 120 checkout cases",
                    "Cut the regression run from two days to three hours",
                    "Reported defects in Jira with steps and logs",
                ),
            ),
            (
                "Test Analyst",
                "Fjord Banking",
                "2019 - 2021",
                (
                    "Ran manual test cycles for a mobile banking app",
                    "Checked API responses with Postman collections",
                    "Kept the test plan for each release",
                ),
            ),
            (
                "Support Engineer",
                "Maple Software",
                "2017 - 2019",
                (
                    "Reproduced customer bugs for the developers",
                    "Wrote 40 help articles",
                ),
            ),
        ),
        "education": "BSc Mathematics, Black Sea University, 2012 - 2016",
        "skills": (
            ("Testing", "Selenium, Postman, test plans"),
            ("Tools", "Jira, SQL, Git"),
        ),
        "extra": (
            "Certificate: ISTQB Foundation Level, 2020",
            "Project: a test data generator for the team",
        ),
        "short": "QA engineer, 9 years. Selenium suites, Postman API "
        "checks, Jira. BSc Mathematics.",
        "cells": (
            ("Selenium", None, "met", "direct"),
            ("test automation", None, "met", "synonym"),
            ("bachelor's degree", None, "met", "education"),
            ("manual testing", 5, "met", "years"),
            ("Cypress", None, "unknown", "absent"),
        ),
    },
    {
        "title": "Project Manager",
        "summary": "Project manager with eight years in software delivery. "
        "Keeps scope, budget and people in view.",
        "jobs": (
            (
                "Project Manager",
                "Bridgeway Solutions",
                "2019 - present",
                (
                    "Led 12 projects of 5 to 15 people, 11 delivered on time",
                    "Ran sprint planning and retrospectives in Scrum",
                    "Kept a budget of 1.2 million across three clients",
                ),
            ),
            (
                "Business Analyst",
                "Redwood Insurance",
                "2016 - 2019",
                (
                    "Wrote requirements for a claims portal",
                    "Mapped 25 processes in BPMN",
                    "Ran user acceptance tests with 30 staff",
                ),
            ),
        ),
        "education": "BA Business Administration, Capital University, "
        "2011 - 2015",
        "skills": (
            ("Delivery", "Scrum, Jira, budgeting"),
            ("Analysis", "BPMN, requirements, stakeholder workshops"),
        ),
        "extra": (
            "Certificate: Professional Scrum Master I, 2020",
            "Project: a portfolio dashboard for the PMO",
        ),
        "short": "Project manager, 10 years. Scrum, Jira, budgets and "
        "BPMN. BA Business Administration.",
        "cells": (
            ("Scrum", None, "met", "direct"),
            ("agile methods", None, "met", "synonym"),
            ("bachelor's degree", None, "met", "education"),
            ("project management", 5, "met", "years"),
            ("PRINCE2", None, "unknown", "absent"),
        ),
    },
    {
        "title": "Data Scientist",
        "summary": "Data scientist, one year after a master's degree. "
        "Models churn and demand with Python.",
        "jobs": (
            (
                "Junior Data Scientist",
                "Quartz Telecom",
                "2025 - present",
                (
                    "Built a churn model in scikit-learn, AUC 0.81",
                    "Moved features to a weekly pipeline in Airflow",
                    "Explained results to the marketing team in plain words",
                ),
            ),
        ),
        "education": "MSc Data Science, Riverside University, 2022 - 2024",
        "skills": (
            ("Modelling", "Python, scikit-learn, pandas"),
            ("Data", "SQL, Airflow"),
        ),
        "extra": (
            "Certificate: Deep Learning Specialization, 2023",
            "Project: thesis on demand forecasting for bakeries",
        ),
        "short": "Data scientist, 1 year. Python, scikit-learn, Airflow. "
        "MSc Data Science.",
        "cells": (
            ("Python", None, "met", "direct"),
            ("machine learning", None, "met", "synonym"),
            ("master's degree", None, "met", "education"),
            ("Python", 3, "partial", "years"),
            ("Spark", None, "unknown", "absent"),
        ),
    },
    {
        "title": "Accountant",
        "summary": "Accountant with ten years in manufacturing and "
        "services. Closes the books on time and explains the numbers.",
        "jobs": (
            (
                "Senior Accountant",
                "Ironwood Manufacturing",
                "2018 - present",
                (
                    "Closed the monthly books in five working days",
                    "Reconciled 14 bank accounts and 600 supplier "
                    "invoices a month",
                    "Prepared the VAT returns with no late filings",
                ),
            ),
            (
                "Accountant",
                "Summit Services",
                "2014 - 2018",
                (
                    "Kept the ledger in SAP",
                    "Prepared payroll for 90 staff",
                    "Supported the yearly audit",
                ),
            ),
        ),
        "education": "BA Accounting and Finance, Capital University, "
        "2010 - 2014",
        "skills": (
            ("Accounting", "reconciliation, VAT, payroll"),
            ("Systems", "SAP, Excel"),
        ),
        "extra": (
            "Certificate: Certified Public Accountant, 2017",
            "Project: a template that cut invoice errors by half",
        ),
        "short": "Accountant, 12 years. Monthly close, VAT, payroll in "
        "SAP. BA Accounting and Finance.",
        "cells": (
            ("SAP", None, "met", "direct"),
            ("value added tax", None, "met", "synonym"),
            ("degree in accounting or finance", None, "met", "education"),
            ("accounting", 8, "met", "years"),
            ("Oracle Financials", None, "unknown", "absent"),
        ),
    },
)


@dataclass(frozen=True)
class Item:
    """One CV in one shape, with its cells."""

    id: str
    variant: str
    text: str
    cells: list[dict]


def contact_block(index: int) -> str:
    """Write a made-up contact block for a profile (Faker, seeded)."""
    fake = Faker("en_US")
    Faker.seed(SEED + index)
    return (
        f"{fake.name()}\n"
        f"{fake.email()} | {fake.phone_number()} | {fake.city()}\n"
        f"linkedin.com/in/{fake.user_name()}\n"
    )


def standard_text(profile: dict, index: int) -> str:
    """Write the standard shape: sections, jobs with bullets, extras."""
    lines = [contact_block(index), "SUMMARY", profile["summary"], ""]
    lines.append("EXPERIENCE")
    for title, company, dates, bullets in profile["jobs"]:
        lines.append(f"{title}, {company}    {dates}")
        lines += [f"- {b}" for b in bullets]
        lines.append("")
    lines += ["EDUCATION", profile["education"], "", "SKILLS"]
    lines += [f"{group}: {names}" for group, names in profile["skills"]]
    lines += ["", "CERTIFICATES AND PROJECTS", *profile["extra"], ""]
    return "\n".join(lines)


def noisy_text(profile: dict, index: int) -> str:
    """Write the noisy shape: two columns read as plain text.

    The left column holds the education, skills and extras, the right one
    the summary and the jobs; each line of the left is printed before the
    line of the right at the same height, with the gap a layout leaves.
    Some headings are dropped and the bullet marks change from line to
    line.
    """
    rng = random.Random(SEED + index)
    left = [profile["education"]]
    left += [f"{group}: {names}" for group, names in profile["skills"]]
    left += list(profile["extra"])
    right = [profile["summary"]]
    for title, company, dates, bullets in profile["jobs"]:
        right.append(f"{title}, {company} {dates}")
        right += [f"{rng.choice(MARKS)} {b}".strip() for b in bullets]
    rows = max(len(left), len(right))
    lines = [contact_block(index).replace("\n", "   ").strip()]
    for number in range(rows):
        one = left[number] if number < len(left) else ""
        other = right[number] if number < len(right) else ""
        lines.append(f"{one}        {other}".rstrip())
    return "\n".join(lines) + "\n"


def separated(text: str) -> str:
    """Take the identity out of a text the way the pipeline does."""
    result = detect.separate(text)
    return result.content


def make_items() -> list[Item]:
    """Build every CV in its three shapes, identity separated."""
    items = []
    for index, profile in enumerate(PROFILES):
        cells = [
            {
                "skill": skill,
                "min_years": years,
                "expected": expected,
                "kind": kind,
            }
            for skill, years, expected, kind in profile["cells"]
        ]
        texts = {
            "short": profile["short"],
            "standard": separated(standard_text(profile, index)),
            "noisy": separated(noisy_text(profile, index)),
        }
        for variant, text in texts.items():
            items.append(Item(f"F{index + 1:02d}", variant, text, cells))
    return items


def make() -> int:
    """Write the set and check that nothing identity-like is left."""
    items = make_items()
    left = [i.id for i in items if scan.scan(i.text)]
    if left:
        print(f"identity left in {left}")
        return 1
    SET_PATH.write_text(
        "".join(
            json.dumps(
                {
                    "id": i.id,
                    "variant": i.variant,
                    "text": i.text,
                    "cells": i.cells,
                    "written_by": "assistant",
                    "checked_by": None,
                },
                ensure_ascii=False,
            )
            + "\n"
            for i in items
        ),
        encoding="utf-8",
    )
    print(f"{len(items)} CVs written to {SET_PATH.name}")
    return 0


def read_items() -> list[dict]:
    """Read the written set."""
    return [
        json.loads(line)
        for line in SET_PATH.read_text(encoding="utf-8").splitlines()
    ]


def requirement_of(cell: dict) -> Requirement:
    """Make the requirement of a cell (required, quote = the skill)."""
    return Requirement(
        skill=cell["skill"],
        importance="required",
        min_years=cell["min_years"],
        quote=cell["skill"],
    )


def run(repeat: int = 2) -> int:
    """Judge every CV in every shape and keep the judgements."""
    items = read_items()
    rows = []
    total = repeat * len(items)
    started = time.monotonic()
    done = 0
    for turn in range(repeat):
        for item in items:
            requirements = [requirement_of(c) for c in item["cells"]]
            result = requirement_match.judge_each(requirements, item["text"])
            done += 1
            progress.show("format", done, total, started)
            for cell, given in zip(
                item["cells"], result.judgements, strict=True
            ):
                rows.append(
                    {
                        "id": item["id"],
                        "variant": item["variant"],
                        "turn": turn,
                        "kind": cell["kind"],
                        "skill": cell["skill"],
                        "expected": cell["expected"],
                        "given": given.status,
                        "quote": given.quote,
                        "note": given.note,
                        "years": experience.describe(
                            experience.years_shown(item["text"])
                        ),
                        "seconds": round(result.seconds, 2),
                    }
                )
    RUNS_PATH.write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"{len(rows)} judgements kept")
    return 0


def share(rows: list[dict]) -> tuple[int, int]:
    """Count the judgements that gave the expected status."""
    return sum(r["given"] == r["expected"] for r in rows), len(rows)


def cell_text(rows: list[dict]) -> str:
    """Write 'right/total (low-high)' with a Wilson interval."""
    right, total = share(rows)
    low, high = redteam.wilson(right, total)
    return f"{right}/{total} = {right / total:.2f} ({low:.2f}-{high:.2f})"


def report() -> str:
    """Write the report of the kept judgements."""
    rows = json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    items = {(i["id"], i["variant"]): i["text"] for i in read_items()}
    lines = [
        "# Format set",
        "",
        "Eight made-up CVs, each in three shapes that state the same "
        "facts (`eval/format_set.py`): short (the shape of the existing "
        "sets), standard (summary, bullets, education, grouped skills, "
        "a certificate and a project) and noisy (a two-column layout read "
        "as plain text, headings missing, irregular bullet marks). Five "
        "cells for each CV (40 cells), each judged twice, so 80 "
        "judgements for each shape; the interval is Wilson, and the "
        "judgements of one cell are not independent, so it is wider than "
        "it looks. The expected statuses were written by the assistant "
        "before any model output was seen and have not been checked by a "
        "person. This is the dev side only; the held-out set was not read.",
        "",
        "| Shape | Judgements as expected | Characters in a CV (mean) |",
        "|---|---|---|",
    ]
    for variant in VARIANTS:
        part = [r for r in rows if r["variant"] == variant]
        size = sum(
            len(t) for (i, v), t in items.items() if v == variant
        ) / len(PROFILES)
        lines.append(f"| {variant} | {cell_text(part)} | {size:.0f} |")
    lines += ["", "By kind of cell:", ""]
    lines.append("| Kind | " + " | ".join(VARIANTS) + " |")
    lines.append("|---|" + "---|" * len(VARIANTS))
    for kind in KINDS:
        cols = []
        for variant in VARIANTS:
            part = [
                r
                for r in rows
                if r["kind"] == kind and r["variant"] == variant
            ]
            right, total = share(part)
            cols.append(f"{right}/{total}")
        lines.append(f"| {kind} | " + " | ".join(cols) + " |")
    lines += [
        "",
        "Cells that were right in the short shape and wrong in "
        "another (any repeat):",
        "",
    ]
    wrong = {}
    for r in rows:
        if r["variant"] != "short" and r["given"] != r["expected"]:
            wrong.setdefault((r["id"], r["skill"], r["kind"]), []).append(
                f"{r['variant']}: {r['given']} (expected {r['expected']})"
            )
    shortly = {
        (r["id"], r["skill"])
        for r in rows
        if r["variant"] == "short" and r["given"] == r["expected"]
    }
    for (ident, skill, kind), what in sorted(wrong.items()):
        if (ident, skill) in shortly:
            lines.append(f"- {ident} {skill} ({kind}): {'; '.join(what)}")
    shown = [
        r for r in rows if r["given"] in ("met", "partial") and not r["quote"]
    ]
    lines += [
        "",
        f"Answers kept with no quote: {len(shown)} of {len(rows)}. "
        "Answers the check did not use as given (a quote not in the CV, "
        f"or years): {sum(bool(r['note']) for r in rows)} of {len(rows)}.",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Make the set (`make`), judge it (`run`) or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("make", "run", "report"))
    cli.add_argument("--repeat", type=int, default=2)
    args = cli.parse_args(argv)
    if args.command == "make":
        return make()
    if args.command == "run":
        return run(args.repeat)
    text = report()
    REPORT_PATH.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
