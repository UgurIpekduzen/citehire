"""The judge's item set: made from the tables without identity."""

import csv
import json
from collections import Counter
from pathlib import Path

import pytest

import config
from eval import judge_items
from src.identity import scan

TITLES = ("Web Developer", "Data Analyst", "QA Engineer")
SKILLS = tuple(f"Skill {c}" for c in "ABCDEFGHIJ")


def write_table(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)


@pytest.fixture(scope="module")
def tables(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Small tables with the columns of the Kaggle set, no people table."""
    root = tmp_path_factory.mktemp("tables")
    ids = [str(i) for i in range(200)]
    jobs = [
        [i, TITLES[(n + k) % 3], "Firm", f"01/{2005 + k * 4}", "present"]
        for n, i in enumerate(ids)
        for k in range(2)
    ]
    write_table(
        root / "04_experience.csv",
        ["person_id", "title", "firm", "start_date", "end_date", "location"],
        [[*r, "Town"] for r in jobs],
    )
    write_table(
        root / "03_education.csv",
        ["person_id", "institution", "program", "start_date", "location"],
        [[i, "School", "Computer Science", "", "Town"] for i in ids],
    )
    write_table(
        root / "05_person_skills.csv",
        ["person_id", "skill"],
        [[i, s] for i in ids for s in SKILLS[:8]],
    )
    return root


def test_the_set_is_the_same_for_a_seed(tables: Path) -> None:
    first = judge_items.build(tables, seed=1)
    second = judge_items.build(tables, seed=1)
    assert first == second


def test_every_kind_has_its_count(tables: Path) -> None:
    items = judge_items.build(tables, seed=2)
    counts = Counter(i.kind for i in items)
    assert counts == {k: n for k, (n, _) in judge_items.KINDS.items()}


def test_a_quote_is_in_the_cv_unless_made_up(tables: Path) -> None:
    for item in judge_items.build(tables, seed=3):
        if item.kind != "false_yes":
            assert item.evidence in item.cv, item.id


def test_no_text_holds_identity(tables: Path) -> None:
    for item in judge_items.build(tables, seed=4):
        text = "\n".join((item.cv, item.question, item.statement))
        assert not scan.scan(text), item.id


def test_a_rare_value_is_left_out(tables: Path, tmp_path: Path) -> None:
    for name in ("03_education", "04_experience", "05_person_skills"):
        (tmp_path / f"{name}.csv").write_text(
            (tables / f"{name}.csv").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    with (tmp_path / "04_experience.csv").open("a", encoding="utf-8") as file:
        file.write("0,Rare Wizard,Firm,01/2001,present,Town\n")
    jobs = judge_items.read_jobs(tmp_path, {"Web Developer"})
    assert all(j.title == "Web Developer" for v in jobs.values() for j in v)


def test_the_people_table_is_not_needed(tables: Path) -> None:
    assert not (tables / "01_people.csv").exists()
    assert judge_items.build_pool(tables, 5)[0]


COMMITTED = [
    json.loads(line)
    for line in judge_items.ITEMS_PATH.read_text(encoding="utf-8").splitlines()
]
DESIGN = [
    json.loads(line)
    for line in judge_items.DESIGN_PATH.read_text(
        encoding="utf-8"
    ).splitlines()
]


def test_the_file_has_the_labelled_count_and_spares() -> None:
    wanted = config.EVAL_JUDGE_LABELED_ITEMS + judge_items.SPARES
    assert len(COMMITTED) == wanted


def test_the_item_file_gives_no_hint_of_the_flaw() -> None:
    keys = {k for row in COMMITTED for k in row}
    assert keys == {
        "id",
        "question",
        "reply",
        "statement",
        "evidence",
        "cv",
        "scored",
    }


def test_the_committed_texts_hold_no_identity() -> None:
    for row in COMMITTED:
        text = "\n".join((row["cv"], row["statement"], row["question"]))
        assert not scan.scan(text), row["id"]


def test_each_score_is_met_for_each_criterion() -> None:
    for criterion in judge_items.CRITERIA:
        found = Counter(d["design"][criterion] for d in DESIGN)
        for score in (0, 1, 2):
            assert found[score] >= judge_items.MIN_PER_SCORE, criterion
