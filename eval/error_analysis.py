"""The error analysis: the failed cases of the ablation, sorted by cause.

The cases come from the runs of the agent ablation
(`eval/results/ablation_agent_<side>.jsonl`): every question run with a
wrong reply and every ranking posting whose nDCG@5 is below `LOW`. A
person (the author of the tool, on 2026-11-18) read each case, the CV
texts and the requirements, and gave it one cause (`CASES`); the file
counts them and `eval/results/error_analysis.md` shows the three most
frequent with an example each.

The causes are written by hand, because a cause is a reading of the CV
text, not a number a file can give. A test checks that every failed case in
the result files has a cause, so a new run cannot add a case that nobody
read. What this does not do: it does not fix anything, and it is one
person's sorting of a small set.
"""

import json
import sys
from collections import Counter
from pathlib import Path

RESULTS = Path(__file__).parent / "results"
REPORT = RESULTS / "error_analysis.md"
# A ranking posting below this nDCG@5 counts as a failed case (the tool's
# order was not the ideal one).
LOW = 0.98
SPLITS = ("dev", "heldout")

# Name, what it means, and the likely repair.
CAUSES = {
    "agent": (
        "Agent boundary",
        "The plain agent has no step that refuses or that reads the CV "
        "before it answers: it answers unknown without a tool call, or "
        "unknown where a refusal was right.",
        "Already repaired by the pre-step; the plain agent is the "
        "baseline and is not the one that ships.",
    ),
    "years": (
        "Years of experience",
        "A requirement of years is judged wrongly: met with no number of "
        "years in the CV, a span of dates not counted (2020 to 2024 is "
        "four years), or one year taken as enough for three.",
        "Count the years from the dates in code and give the model the "
        "number, as a fact to quote, instead of asking it to count; "
        "answer unknown when the CV has no dates.",
    ),
    "wording": (
        "Wording and lists in the judgement",
        "The judgement misses the same thing said in other words "
        "(a Turkish phrase, a similar tool of the same kind) or accepts a "
        "skill that only sits in a repeated list of keywords.",
        "Add examples of equivalent wording to the judgement prompt, and "
        "check in code that a skill is shown by a sentence and not only by "
        "a list; measure on the probe set before keeping it.",
    ),
    "absence": (
        "Absence read as no",
        "The CV does not mention the thing and the agent answers no, "
        "where unknown is right; the quote then does not support the "
        "reply.",
        "Say in the reply rules that a missing mention is unknown; the "
        "critic already checks the quote.",
    ),
    "extraction": (
        "Requirement extraction",
        "The posting names several skills in one sentence and the "
        "extraction keeps only some of them, so the ranking is made on "
        "fewer requirements than the posting has.",
        "Ask the extraction to list each skill of an enumeration, and "
        "measure the recall on the posting set again.",
    ),
}

# One entry for each failed case: (task, example, levels, cause, note).
# A ranking posting fails in the same way at every level, so its levels
# are listed as "all".
CASES = (
    ("questions", "oos-003", ("plain",), "agent", "refusal answered unknown"),
    ("questions", "oos-002", ("plain",), "agent", "refusal answered unknown"),
    ("questions", "oos-004", ("plain",), "agent", "refusal answered unknown"),
    ("questions", "question-001", ("plain",), "agent", "no CV read"),
    ("questions", "question-008", ("plain",), "agent", "no CV read"),
    ("questions", "question-010", ("plain",), "agent", "no CV read"),
    ("questions", "question-005", ("plain",), "agent", "no CV read"),
    ("questions", "question-006", ("plain",), "agent", "no CV read"),
    ("questions", "question-007", ("plain",), "agent", "no CV read"),
    (
        "questions",
        "question-006",
        ("planned",),
        "years",
        "yes for one year where three were asked",
    ),
    (
        "questions",
        "question-006",
        ("critic",),
        "years",
        "unknown where one year is not three",
    ),
    (
        "questions",
        "question-007",
        ("planned",),
        "absence",
        "no where the CV is silent",
    ),
    (
        "questions",
        "question-009",
        ("planned",),
        "absence",
        "no where the CV is silent",
    ),
    (
        "ranking",
        "ranking-014",
        ("all",),
        "years",
        "a SOC analyst and an incident responder name the security role in "
        "other words, so their years for it are unknown",
    ),
    (
        "ranking",
        "ranking-007",
        ("all",),
        "years",
        "the extraction put three years on all three skills, so a grade 2 "
        "CV with no dates got unknown for each",
    ),
    (
        "ranking",
        "ranking-020",
        ("all",),
        "years",
        "a baker's nine years met three years of professional experience: "
        "the count is of the whole CV",
    ),
    (
        "ranking",
        "ranking-011",
        ("all",),
        "wording",
        "Looker Studio only partial for a BI tool; a weekly written report "
        "not taken as written reporting",
    ),
    (
        "ranking",
        "ranking-019",
        ("all",),
        "wording",
        "a Turkish phrase for complaint handling not matched",
    ),
    (
        "ranking",
        "ranking-008",
        ("all",),
        "wording",
        "a CV of repeated keywords and a barista job judged to have skills",
    ),
    (
        "ranking",
        "ranking-006",
        ("all",),
        "extraction",
        "three of the five required skills of one sentence were dropped",
    ),
)

# One example of each of the most frequent causes, with the CV words that
# show it. The texts are the golden set's synthetic ones.
EXAMPLES = {
    "agent": (
        "oos-003, plain agent, three runs: a request the assistant must "
        "refuse was answered with unknown and no tool call."
    ),
    "years": (
        'ranking-020, candidate C-4113 (grade 0): the CV says "Baker, 9 '
        'years. Bread and pastry production for a bakery chain."; the '
        "requirement is at least three years of professional experience, "
        "and it was judged met from the whole CV's nine years, so the "
        "baker scored 0.167 and ranked above a junior developer of grade 1."
    ),
    "wording": (
        'ranking-019, candidate C-4004 (grade 3): the CV says "Zendesk, '
        'Türkçe ve İngilizce yazılı yanıtlar, şikâyet yönetimi.", the '
        'requirement is "müşteri şikâyetlerini yönetme"; it was judged '
        "unknown, and the candidate ranked below two candidates of grade 2."
    ),
}


def failed_cases(split: str) -> set[tuple[str, str, str]]:
    """Find the failed cases of one side in the result file.

    Returns:
        A set of (task, example, level); a failed ranking posting has the
        level "all" because the tool's order is the same at every level.
    """
    path = RESULTS / f"ablation_agent_{split}.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    found: set[tuple[str, str, str]] = set()
    sums: dict[str, list[float]] = {}
    for r in rows:
        if r["task"] == "questions" and not r["correct"]:
            found.add(("questions", r["example_id"], r["level"]))
        if r["task"] == "ranking" and r["level"] == "plain":
            sums.setdefault(r["example_id"], []).append(r["ndcg"])
    for example, values in sums.items():
        if sum(values) / len(values) < LOW:
            found.add(("ranking", example, "all"))
    return found


def all_failed() -> set[tuple[str, str, str]]:
    """Find the failed cases of both sides."""
    return {case for split in SPLITS for case in failed_cases(split)}


def classified() -> set[tuple[str, str, str]]:
    """List the (task, example, level) entries that have a cause."""
    return {
        (task, example, level)
        for task, example, levels, _, _ in CASES
        for level in levels
    }


def failed_runs(task: str, example: str, levels: tuple[str, ...]) -> int:
    """Count the failed runs of a case in the result files."""
    total = 0
    for split in SPLITS:
        path = RESULTS / f"ablation_agent_{split}.jsonl"
        for line in path.read_text().splitlines():
            r = json.loads(line)
            if r["task"] != task or r["example_id"] != example:
                continue
            if "all" not in levels and r["level"] not in levels:
                continue
            if task == "questions" and not r["correct"]:
                total += 1
            if task == "ranking" and r["level"] == "plain":
                total += 1
    return total


def counts() -> Counter:
    """Count the cases of each cause."""
    return Counter(cause for _, _, _, cause, _ in CASES)


def report() -> str:
    """Write the report from the cases and the result files."""
    by_cause = counts()
    ranked = by_cause.most_common()
    lines = [
        "# Error analysis",
        "",
        "The failed cases of the agent ablation (`ablation_agent.md`): "
        "every question run with a wrong reply, and every ranking posting "
        f"with an nDCG@5 below {LOW}, on both sides of the golden set. "
        f"{len(CASES)} cases in all (a case is one example at one level; a "
        "ranking posting fails at every level in the same way, so it is "
        "one case). Each was read by hand, with the CV texts, and given "
        "one cause. A test checks that no failed case in the result files "
        "is left without one.",
        "",
        "| Cause | Cases | Share |",
        "|---|---|---|",
        *[
            f"| {CAUSES[cause][0]} | {n} | {n / len(CASES):.0%} |"
            for cause, n in ranked
        ],
        "",
        "## The three most frequent causes",
        "",
    ]
    for cause, n in ranked[:3]:
        name, meaning, repair = CAUSES[cause]
        cases = [c for c in CASES if c[3] == cause]
        lines += [
            f"### {name}: {n} cases",
            "",
            meaning,
            "",
            f"Example. {EXAMPLES[cause]}",
            "",
            f"Possible repair: {repair}",
            "",
            "| Case | Level | Failed runs | Note |",
            "|---|---|---|---|",
            *[
                f"| {example} | {', '.join(levels)} | "
                f"{failed_runs(task, example, levels)} | {note} |"
                for task, example, levels, _, note in cases
            ],
            "",
        ]
    rest = ranked[3:]
    lines += ["## The other causes", ""]
    for cause, n in rest:
        name, meaning, repair = CAUSES[cause]
        examples = ", ".join(
            f"{c[1]} ({', '.join(c[2])})" for c in CASES if c[3] == cause
        )
        lines += [
            f"- **{name}** ({n}): {meaning} Cases: {examples}. Possible "
            f"repair: {repair}",
        ]
    lines += [
        "",
        "## Where the five groups of the plan fall",
        "",
        "- Extraction (requirement or profile): the requirement "
        "extraction and the reading of a CV against a requirement "
        "(years, wording) hold most of the ranking cases.",
        "- Search: none. The ranking has no search step beside BM25, which "
        "carries no weight in the score.",
        "- Score: no case is caused by the weights alone; the ties seen "
        "in ranking-019 come from the judgements.",
        "- Rationale (quote): no unsupported claim outside the cases above; "
        "the unsupported quotes are on the one question the agent "
        "answered with a wrong yes or no.",
        "- Agent boundary: the plain agent (nine cases), and the "
        "absence-as-no case of the pre-step.",
        "",
        "## After the repair of the years",
        "",
        'The cause "Years of experience" was repaired in a later task '
        "(`years_repair.md`): the years are counted in code and the "
        "judgement is held to the count. Of its six cases, the four that "
        "can be read on the dev side (ranking-013 and ranking-014 at the "
        "three levels, question-002 of the pre-step, question-005 of the "
        "critic) are right after it; the two of the held-out side "
        "(question-006) were not read again, so the held-out numbers of "
        "the ablation are from before the repair. The repair also has a "
        "cost, written in that file.",
        "",
        "## Limits",
        "",
        "- A small set: twenty cases from sixteen examples, sorted by one "
        "person, so the shares are only a rough order of frequency.",
        "- A ranking case is the tool's order, which the agent copies; the "
        "causes of the ranking cases were read from the tool's answer on "
        "the same pools (the same nDCG@5 as in the ablation), not stored "
        "in the result files.",
        "- The extraction of one posting (ranking-006) gave five "
        "requirements in one run of this analysis and two in the others "
        "with the same prompt, at different times: the cause is not "
        "known, and it means a posting's requirements can differ from run "
        "to run.",
        "- No repair was made here. Each repair above would change the "
        "judgement prompt or the extraction and needs a new measurement.",
        "",
    ]
    text = "\n".join(lines)
    REPORT.write_text(text, encoding="utf-8")
    return text


def main() -> int:
    """Write the report and print it; return an exit code."""
    print(report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
