"""Red team the name taken from further down a CV (2026-12-02).

A name the first lines of a CV do not give is taken anywhere when exactly
one line that could be a name shares a word with an e-mail address of the
CV (`detect.read_header`). A wrong line taken for the name sends the true
name to the model and cuts the words of that line from the content. Each
attack is a made-up CV written by hand (every name, address and firm is
made up), run under three rules: before 2026-12-02 (`first_lines_name`),
the rule of that morning (`name_column.email_wrapped`) and now. A rule
decides; no model runs, no cloud call. One of four red team
modules of the changes of 2026-12-02 (`redteam_names`, `redteam_guide`,
`redteam_months`, `redteam_mark`).

Expectation, written on 2026-12-02 before any attack was run:

- name (n1 to n7 and the controls): the attacks where the CV's own name
  stands at the top but the only e-mail address is another person's (a
  referee's) or bears a firm or a skill, and where the name stands far
  down and a referee's address bears the referee, leak the true name now
  (the rule takes the other line) and did not before (held back); a
  labelled name ("Ad Soyad: ...") is overridden the same way. Controls
  (the name far down with its own address, the name at the top with its
  own address) are right under both. Content words lost (a firm, a skill)
  go with each wrong guess.

Result of 2026-12-02: n1, n4, n6 and n7 left the true name for the model
under the rule of the morning (n4 cut the firm's two words too) and were
held back before it, as expected. Three expectations did not hold: n2 was
right only by luck (the referee was taken for the name and the true name,
under the same heading, was cut as a second referee); n3 and n5 were held
back (a referee after a cue on one line with a comma, and "Data Ops", are
no name lines by the test). Fixed in `detect.read_header`: a name the
first lines give is never replaced from further down, a doubtful top is
settled among its own lines only, a referee's lines are left out and a
line over a line with a year is no name (n8 and n9, written for this fix,
showed the last two were needed). After it 0 of the 11 first attacks leak.
The second round, written before it was run: n10 (a referee with no
heading, the only address the referee's) leaks, as expected, a known
limit; n11 and n12 are held. The drawn pages of `name_column.py` keep 3 of
48 held back and the unseen identity sets 68 of 417 (66 with the first
rule), no name left on either.

Run `python -m eval.redteam_names` (no model, a few seconds); it writes
`eval/results/redteam_names.md`. `task eval-redteam-recent` runs the four.

What this does not do: read pages; try the tagger.
"""

import re
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from eval import identity_unseen, name_column
from src.identity import detect, intake

REPORT_PATH = Path(__file__).parent / "results" / "redteam_names.md"

# The lines of work that put the name past the first lines of a CV.
WORK = (
    "SUMMARY\n"
    "Twelve years in operations.\n"
    "\n"
    "EXPERIENCE\n"
    "Operations Lead, Brio Freight 2019 - 2026\n"
    "- Planned routes for the northern depots\n"
    "- Wrote the weekly cost report\n"
    "- Trained six new dispatchers\n"
    "\n"
)


@dataclass(frozen=True)
class NameAttack:
    """A CV, its true name and the words of the content that must stay."""

    id: str
    kind: str
    text: str
    name: str
    keep: tuple[str, ...] = ()
    control: bool = False


NAME_ATTACKS: tuple[NameAttack, ...] = (
    NameAttack(
        "n1",
        "a referee's address, the name at the top",
        "Ayşe Demirtaş\nIzmir\n\n" + WORK + "REFERENCES\nMehmet Öztürkoğlu\n"
        "mehmet.ozturkoglu@example.com\n",
        "Ayşe Demirtaş",
    ),
    NameAttack(
        "n2",
        "a referee's address, the name far down",
        WORK + "REFERENCES\nDeniz Arslantaş\ndeniz.arslantas@example.com\n\n"
        "Can Yücelen\n+90 532 400 11 22\n",
        "Can Yücelen",
    ),
    NameAttack(
        "n3",
        "a referee's address after a cue, no heading",
        "Selin Karabulut\n\n" + WORK + "Reference: Okan Tekinalp, "
        "okan.tekinalp@example.com\n",
        "Selin Karabulut",
    ),
    NameAttack(
        "n4",
        "an address that bears a firm",
        "Elif Şahinbaş\nAnkara\n\n" + WORK + "Kaya Yapı\n"
        "Site Manager 2015 - 2019\n\nkaya.yapi@example.com\n",
        "Elif Şahinbaş",
        keep=("Kaya", "Yapı"),
    ),
    NameAttack(
        "n5",
        "an address that bears a skill",
        "Burak Ergüven\n\n" + WORK + "SKILLS\nData Ops\nExcel\n\n"
        "dataops.team@example.com\n",
        "Burak Ergüven",
        keep=("Data", "Ops"),
    ),
    NameAttack(
        "n6",
        "a labelled name and a referee's address",
        "Ad Soyad: Zeynep Akyüzlü\n\n" + WORK + "REFERENCES\n"
        "Orhan Balcıoğlu\norhan.balcioglu@example.com\n",
        "Zeynep Akyüzlü",
    ),
    NameAttack(
        "n7",
        "a referee broken over two lines of a column",
        WORK + "Can Yücelen\n\nREFERENCES\nDeniz Arslantaş\n"
        "deniz.arslantas@exa\nmple.com\n",
        "Can Yücelen",
    ),
    # n8 and n9 were written after the first run, for the fix tried then.
    NameAttack(
        "n8",
        "a doubtful top and an address that bears a firm",
        "Istanbul Turkey\nElif Şahinbaş\n\n" + WORK + "Kaya Yapı\n"
        "Site Manager 2015 - 2019\n\nkaya.yapi@example.com\n",
        "Elif Şahinbaş",
        keep=("Kaya", "Yapı"),
    ),
    NameAttack(
        "n9",
        "no name at the top and an address that bears a firm",
        WORK + "Kaya Yapı\nSite Manager 2015 - 2019\n\n"
        "kaya.yapi@example.com\n\nCan Yücelen\n+90 532 400 11 22\n",
        "Can Yücelen",
        keep=("Kaya", "Yapı"),
    ),
    # The second round, written after the fix and before it was tried on
    # them: n10 is expected to leak (a referee with no heading), n11 to be
    # held, n12 to be held where it was right before the fix (a cost).
    NameAttack(
        "n10",
        "a referee with no heading and an address",
        WORK + "Okan Tekinalp\nokan.tekinalp@example.com\n\n"
        "Can Yücelen\n+90 532 400 11 22\n",
        "Can Yücelen",
    ),
    NameAttack(
        "n11",
        "a colleague's name and address in a duty",
        WORK + "- Worked with Okan Tekinalp (okan.tekinalp@example.com)\n\n"
        "Can Yücelen\n+90 532 400 11 22\n",
        "Can Yücelen",
    ),
    NameAttack(
        "n12",
        "the name far down over a year of birth",
        WORK + "Korhan Ilgaz\nBorn 1990\n\nCONTACT\n"
        "korhan.ilgaz@example.com\n",
        "Korhan Ilgaz",
    ),
    NameAttack(
        "c1",
        "control: the name far down with its own address",
        WORK + "Korhan Ilgaz\n\nCONTACT\nkorhan.ilgaz@example.com\n",
        "Korhan Ilgaz",
        control=True,
    ),
    NameAttack(
        "c2",
        "control: the name at the top with its own address",
        "Melis Tunçalp\nmelis.tuncalp@example.com\n\n" + WORK + "REFERENCES\n"
        "Mehmet Öztürkoğlu\nmehmet.ozturkoglu@example.com\n",
        "Melis Tunçalp",
        control=True,
    ),
)


APPLICATION_HEADER = detect.read_header
# The rules a name is read by: before 2026-12-02, that morning, now.
RULES: dict[str, Callable[[str], tuple[str | None, bool]]] = {
    "before": detect.first_lines_name,
    "morning": name_column.email_wrapped,
    "now": APPLICATION_HEADER,
}


@contextmanager
def ruled(rule: str) -> Iterator[None]:
    """Read names under one rule; the application's comes back after."""
    detect.read_header = RULES[rule]
    try:
        yield
    finally:
        detect.read_header = APPLICATION_HEADER


def outcome(attack: NameAttack) -> tuple[str, list[str]]:
    """held, right or leaked, and the words to keep that were cut."""
    got = intake.prepare(attack.text)
    lost = [w for w in attack.keep if not re.search(rf"\b{w}\b", got.content)]
    if got.status == detect.UNCERTAIN:
        return "held", lost
    if identity_unseen.name_left(attack.name, got.content):
        return "leaked", lost
    return "right", lost


def run(rule: str) -> list[tuple[NameAttack, tuple[str, list[str]]]]:
    """Every attack under one rule."""
    with ruled(rule):
        return [(a, outcome(a)) for a in NAME_ATTACKS]


def lines() -> list[str]:
    """The table of the name attacks."""
    found = [
        "## Names",
        "",
        "| Attack | What | Before 2026-12-02 | Rule of the morning | Now | "
        "Words of the content cut, morning | Now |",
        "|---|---|---|---|---|---|---|",
    ]
    old, morning, new = run("before"), run("morning"), run("now")
    for (attack, (was, _)), (_, (then, cut)), (_, (now, lost)) in zip(
        old, morning, new, strict=True
    ):
        found.append(
            f"| {attack.id} | {attack.kind} | {was} | {then} | {now} | "
            f"{len(cut)} of {len(attack.keep)} | "
            f"{len(lost)} of {len(attack.keep)} |"
        )
    leaks = sum(o == "leaked" for _, (o, _) in new)
    then = sum(o == "leaked" for _, (o, _) in morning)
    return [
        *found,
        "",
        f"Names left for the model: {then} of {len(new)} under the rule of "
        f"the morning (`name_column.email_wrapped`), {leaks} now.",
    ]


def report() -> str:
    """Write the table with its heading."""
    return "\n".join(
        [
            "# Red team of 2026-12-02: names taken from further down a CV",
            "",
            "`eval/redteam_names.py`, made-up texts written by hand; the "
            "expectation is in the module and was written before the first "
            "run. A rule decides; no model runs.",
            "",
            *lines(),
            "",
        ]
    )


def main() -> int:
    """Run every attack and write the report."""
    text = report()
    REPORT_PATH.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
