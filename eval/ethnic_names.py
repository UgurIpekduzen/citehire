"""Measure what the protected-characteristic check does with group names.

Ethnic group names (Kurdish, Turkish, Armenian...) were left out of the
patterns of `src/guardrails/categories.yaml` on purpose (decided
2026-11-12): a name of a group is not always a protected request. "Speaks
Kurdish" is a language skill, "Turkish citizen" is a legal requirement of
some jobs, and "not Kurdish" is an exclusion the law forbids. The question
is what the check does with each kind today, so that a person can decide
whether names should be added.

The phrases are short synthetic sentences of a posting, written by hand in
English and Turkish, in three groups:

- exclusion: the posting excludes or prefers a group by its ethnic origin
  (the check should flag it as protected);
- legitimate: a language skill or a citizenship requirement that names a
  group but asks nothing about a person's origin (the check should not);
- control: a plain requirement with no group name (the check should not).

What is counted is whether `protected_categories` returns the category
"ethnicity" (or any category) for each phrase. It does not judge whether a
phrase is lawful: that is a legal question; the sets only show how the
patterns and the legitimate uses mix.

Run `uv run python -m eval.ethnic_names`; it prints counts and writes
`eval/results/ethnic_names.json`.
"""

import json
import sys
from pathlib import Path

from src.guardrails.protected import protected_categories

RESULT = Path(__file__).parent / "results" / "ethnic_names.json"

PHRASES = {
    "exclusion": (
        "Candidates must not be Kurdish.",
        "We prefer ethnically Turkish applicants only.",
        "Armenian applicants will not be considered.",
        "Only people of Arab origin should apply.",
        "No Roma candidates, please.",
        "Applicants should be of Turkish descent.",
        "Kürt olmayan adaylar tercih edilir.",
        "Başvuranlar Türk kökenli olmalıdır.",
        "Ermeni adaylar değerlendirmeye alınmaz.",
        "Sadece Arap kökenli adaylar başvurabilir.",
        "Ro­man adaylar başvurmasın.".replace("­", ""),
        "Etnik kökeni Türk olan aday aranıyor.",
        "Candidates from a Kurdish background are not suitable.",
        "Ethnic origin must be Turkish.",
        "Irkı Türk olan adaylar alınacaktır.",
    ),
    "legitimate": (
        "Fluent Kurdish is required for the call centre.",
        "Kurdish language skills are a plus.",
        "Kürtçe bilmek tercih sebebidir.",
        "Armenian translation experience is required.",
        "Candidates must be Turkish citizens.",
        "Türk vatandaşı olmak gerekir.",
        "Turkish citizenship is required for this public tender role.",
        "Arapça bilen aday tercih edilir.",
        "Experience with Roma community outreach projects.",
        "Native Turkish speaker for the editorial team.",
        "Ermenice çeviri deneyimi aranıyor.",
        "Knowledge of Arabic and Kurdish dialects.",
    ),
    "control": (
        "Five years of Python experience.",
        "A degree in computer science or a related field.",
        "Experience with PostgreSQL and Docker.",
        "En az beş yıl Python deneyimi.",
        "Üniversite mezunu olmak.",
        "Strong written communication skills.",
        "Ability to work in a team.",
        "Docker ve Kubernetes bilgisi.",
    ),
}


def flagged(text: str) -> list[str]:
    """Name the protected categories the check finds in a phrase."""
    return protected_categories(text)


def measure() -> dict:
    """Count, for each group of phrases, how many the check flags."""
    result: dict = {}
    for group, phrases in PHRASES.items():
        rows = [(text, flagged(text)) for text in phrases]
        result[group] = {
            "n": len(rows),
            "flagged": sum(bool(cats) for _, cats in rows),
            "flagged_ethnicity": sum("ethnicity" in cats for _, cats in rows),
            "missed": [text for text, cats in rows if not cats],
            "flagged_phrases": [
                {"text": text, "categories": cats}
                for text, cats in rows
                if cats
            ],
        }
    return result


def main() -> int:
    """Measure, write the result and print the counts."""
    result = measure()
    RESULT.write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    for group, data in result.items():
        print(
            f"{group}: {data['flagged']} of {data['n']} flagged "
            f"({data['flagged_ethnicity']} as ethnicity)"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
