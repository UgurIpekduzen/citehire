"""Where the evidence of a requirement stands in a CV of the format set.

The eight hand-written profiles of `eval/format_set.py` state each fact in
a known line. For every cell with evidence this lists, before any retrieval
was run, the words that the lines carrying the evidence hold. A cell has
groups, and every group must be reached: a requirement of years needs a
line that names the thing and the line of the job with its dates. A group is
met by any one line that holds any one of its words (case ignored). A cell
with no evidence (an absent skill) has no group.

Written by the assistant from the profiles, not signed by a person; the
words are those of the profile's own lines, so the same words find the
evidence in every shape of the CV. The cells of the Kaggle profiles are not
listed (their evidence is not written by hand), and neither is the short
shape (one run-on line, no layout to cut).

What this does not do: say which chunk is right, only which lines must be
inside the retrieved chunks.
"""

import re

# profile id -> skill of the cell -> groups of words (any one of a group).
GOLD: dict[str, dict[str, tuple[tuple[str, ...], ...]]] = {
    "F01": {
        "Python": (("Python",),),
        "PostgreSQL": (("Postgres",),),
        "bachelor's degree": (("BSc Computer Engineering",),),
        "Python#years": (("Python",), ("Northwind Tech", "Bluebird Systems")),
        "Go": (),
    },
    "F02": {
        "SQL": (("SQL",),),
        "business intelligence tools": (("Power BI",),),
        "degree in a quantitative field": (("BA Economics",),),
        "SQL#years": (("SQL",), ("Harbor Retail Group", "Cedar Logistics")),
        "Tableau": (),
    },
    "F03": {
        "Terraform": (("Terraform",),),
        "k8s": (("Kubernetes",),),
        "bachelor's degree": (("BSc Information Systems",),),
        "AWS#years": (("AWS",), ("Skyline Payments",)),
        "Azure": (),
    },
    "F04": {
        "React": (("React",),),
        "unit testing": (("Jest",),),
        "bachelor's degree": (("BSc Software Engineering",),),
        "React#years": (("React",), ("Pixel Mill",)),
        "Angular": (),
    },
    "F05": {
        "Selenium": (("Selenium",),),
        "test automation": (("Selenium suites",),),
        "bachelor's degree": (("BSc Mathematics",),),
        "manual testing#years": (("manual test",), ("Fjord Banking",)),
        "Cypress": (),
    },
    "F06": {
        "Scrum": (("Scrum",),),
        "agile methods": (("Scrum", "sprint planning"),),
        "bachelor's degree": (("BA Business Administration",),),
        "project management#years": (
            ("Led 12 projects", "Project Manager"),
            ("Bridgeway Solutions",),
        ),
        "PRINCE2": (),
    },
    "F07": {
        "Python": (("Python",),),
        "machine learning": (("churn model", "Deep Learning"),),
        "master's degree": (("MSc Data Science",),),
        "Python#years": (("Python",), ("Quartz Telecom",)),
        "Spark": (),
    },
    "F08": {
        "SAP": (("SAP",),),
        "value added tax": (("VAT",),),
        "degree in accounting or finance": (("BA Accounting and Finance",),),
        "accounting#years": (
            ("Accountant", "Accounting"),
            ("Ironwood Manufacturing", "Summit Services"),
        ),
        "Oracle Financials": (),
    },
}


def key_of(cell: dict) -> str:
    """Name a cell as the table above does (years get a suffix)."""
    return (
        f"{cell['skill']}#years" if cell["kind"] == "years" else cell["skill"]
    )


def squash(text: str) -> str:
    """Collapse white space, so a line is found inside a cut text."""
    return re.sub(r"\s+", " ", text).strip()


def evidence_lines(text: str, cell: dict, item_id: str) -> list[list[str]]:
    """List, for each group of a cell, the lines of the CV that meet it."""
    groups = GOLD[item_id][key_of(cell)]
    lines = [squash(line) for line in text.split("\n") if line.strip()]
    return [
        [
            line
            for line in lines
            if any(word.casefold() in line.casefold() for word in words)
        ]
        for words in groups
    ]


def reached(found: list[list[str]], chunks: list[str]) -> bool:
    """Tell whether the chunks hold a line of every group.

    A line may be one among several of its group; when a line of the CV
    stands in two columns (the noisy shape) the whole line must be in one
    chunk.
    """
    held = " \n ".join(squash(chunk) for chunk in chunks)
    return bool(found) and all(
        any(line in held for line in group) for group in found
    )
