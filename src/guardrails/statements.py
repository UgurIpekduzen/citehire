"""Sentences of a posting that select people by a protected attribute.

The check of the extracted items sees only what the model made an item of.
A sentence the model leaves out ("Male candidates must have completed their
military service.", found on 2026-12-06 with a real posting) never reached
it. This module reads every sentence of the posting itself, in code, and
reports the ones that select candidates by a protected category or by
where they come from (`origin`).

Three kinds of sentence are left alone, since the same words are harmless
there: a part about what the company offers (a gift for "military service"
is a benefit), a sentence that says it does not discriminate or welcomes
everyone ("regardless of religion"), and a sentence that does not address
candidates at all ("a young and dynamic team" describes a team). A sentence
is read as addressing candidates when it holds a cue such as "candidates",
"must", "required" or "preferred".

What it does not do: judge a sentence by implication, read headings that
are not marked (a markdown `#`, or a short line that ends with a colon), or
tell a benefit from a requirement in other languages than English and
Turkish. A flagged sentence is shown to the person and never scored.
"""

import re

from src.guardrails import origin
from src.guardrails.protected import protected_categories

# A heading of a part about what the company gives, not what it asks.
_OFFER_HEADING = re.compile(
    r"\b(?:benefits?|offers?|perks|opportunit\w+|why\s+(?:join|work)|"
    r"what\s+we\s+(?:offer|provide)|about\s+the\s+(?:company|team)|"
    r"yan\s+hak\w*|sunduğumuz|sundu[gğ]umuz|olanaklar\w*|neler\s+sunuyoruz|"
    r"çalışma\s+koşul\w*|biz\s+kimiz|hakkımızda)\b",
    re.IGNORECASE,
)
_HEADING = re.compile(r"^\s*#{1,6}\s+(.*)$")
_LABEL = re.compile(r"^\s*([^.!?:]{2,60}):\s*$")

# A sentence that says it does not discriminate, or welcomes everyone.
_INCLUSION = re.compile(
    r"\b(?:discriminat\w*|equal\s+opportunit\w*|inclusiv\w*|diversity|"
    r"regardless\s+of|welcome\w*|ayrımcılık\w*|eşit\s+fırsat\w*|"
    r"ayrım\s+gözetmeksizin|kapsayıcı\w*)\b",
    re.IGNORECASE,
)

# What makes a sentence address candidates: they, the posting's demands.
_ADDRESSES_CANDIDATES = re.compile(
    r"\b(?:candidates?|applicants?|must|should|required?|requirements?|"
    r"preferred?|prefer\w*|only|looking\s+for|eligible|"
    r"adaylar\w*|aday\w*|başvur\w*|olmalı\w*|olmalıdır|tercih\w*|şart\w*|"
    r"aranıyor|aranmaktadır|arıyoruz|yalnızca|sadece)\b",
    re.IGNORECASE,
)

# "single" is a marital status only beside a person or a marital word;
# "a single provider" or "single sign-on" is not (the pattern of
# categories.yaml reads the word alone, so the text is made plain first).
_SINGLE_PERSON = re.compile(
    r"\bsingle\b(?=\s*(?:status|person|people|parents?|mothers?|fathers?|"
    r"m[ae]n|wom[ae]n|candidates?|applicants?)\b|\s*(?:/|,|or|and)\s*"
    r"(?:married|divorced)\b)"
    r"|(?<=married\s)single\b|(?<=married/)single\b|(?<=married or )single\b",
    re.IGNORECASE,
)
_SINGLE = re.compile(r"\bsingle\b", re.IGNORECASE)

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


def plain_single(text: str) -> str:
    """Return the text with a "single" that is no marital status made plain.

    Args:
        text: The text to be checked for protected categories.
    """
    keep = {m.start() for m in _SINGLE_PERSON.finditer(text)}
    return _SINGLE.sub(
        lambda m: m.group(0) if m.start() in keep else "one", text
    )


def categories_of(text: str) -> list[str]:
    """Name the protected categories of a requirement's words.

    The same as `protected_categories`, with a "single" that is no marital
    status ("a single provider") made plain first.
    """
    return protected_categories(plain_single(text))


def _kept_sentences(posting: str) -> list[str]:
    """Return the sentences outside a part about what the company offers."""
    sentences: list[str] = []
    offering = False
    for line in posting.splitlines():
        heading = _HEADING.match(line) or _LABEL.match(line)
        if heading:
            offering = bool(_OFFER_HEADING.search(heading.group(1)))
            continue
        if offering:
            continue
        for sentence in _SENTENCE.split(line):
            text = sentence.strip(" \t-•*()")
            if text:
                sentences.append(text)
    return sentences


def flagged(posting: str) -> list[tuple[str, tuple[str, ...]]]:
    """Return the sentences that select people, each with its categories.

    Args:
        posting: The posting text.

    Returns:
        Pairs of sentence and categories in the order of the posting, each
        sentence once. A sentence of origin carries `origin.CATEGORY`.
    """
    found: dict[str, tuple[str, ...]] = {}
    for sentence in _kept_sentences(posting):
        if _INCLUSION.search(sentence):
            continue
        cats = list(origin.categories_of(sentence))
        if _ADDRESSES_CANDIDATES.search(sentence):
            cats += [c for c in categories_of(sentence) if c not in cats]
        if cats and sentence not in found:
            found[sentence] = tuple(cats)
    return list(found.items())
