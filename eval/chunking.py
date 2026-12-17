"""Ways to cut the text of a CV into chunks, to try before any is used.

A retrieval step would hand the judgement only the parts of a CV that
bear on a requirement. What a chunk is decides what can be found: a chunk
that is too small loses the line next to it (the dates of a job), one that
is too large brings the rest of the CV back. Four strategies are tried:

- `fixed40` and `fixed100`: windows of 40 and 100 words that overlap by a
  quarter and a fifth, blind to the layout;
- `section`: one chunk for each part of the CV under a heading
  (`src.sections`), plus the lines above the first heading;
- `item`: one chunk for each line (a bullet, a job's heading, a line of
  skills);
- `item_title`: like `item`, but a bullet under a job also carries that
  job's heading line, so the dates and the employer travel with it.

A chunk is only its text. What this module does not do: find the
requirement's chunks (`eval/chunk_retrieval.py` does), repair a CV that
its parts were read wrongly from, or run in the application.
"""

import re

from src import sections

STRATEGIES = ("fixed40", "fixed100", "section", "item", "item_title")
# Window and step in words: a quarter and a fifth of overlap.
WINDOWS = {"fixed40": (40, 30), "fixed100": (100, 80)}
DATE = re.compile(r"\b(?:19|20)\d{2}\b|present|günümüz", re.IGNORECASE)


def fixed(text: str, size: int, step: int) -> list[str]:
    """Cut the text into windows of `size` words, `step` words apart."""
    words = text.split()
    chunks = []
    for start in range(0, max(len(words), 1), step):
        chunk = words[start : start + size]
        if chunk:
            chunks.append(" ".join(chunk))
        if start + size >= len(words):
            break
    return chunks


def by_section(text: str) -> list[str]:
    """Cut the text at its headings; the lines above the first stay."""
    found = ["\n".join(lines).strip() for lines in sections.parts(text)]
    return [chunk for chunk in found if chunk]


def is_job_heading(line: str) -> bool:
    """Tell a job's heading line (title, employer, dates) from a bullet."""
    return bool(DATE.search(line)) and not re.match(r"^\s*[-•*o›–]\s", line)


def by_item(text: str, titled: bool = False) -> list[str]:
    """Cut the text into lines; a bullet may carry its job's heading.

    The heading is taken only inside a part that the headings of the CV
    name as experience: without a heading there is no part, and a line of
    dates there may be a study's.
    """
    chunks = []
    kind = None
    heading = ""
    for line in text.split("\n"):
        found = sections.heading_kind(line)
        if found:
            kind, heading = found, ""
        stripped = line.strip()
        if not stripped:
            continue
        if kind == "experience" and is_job_heading(line):
            heading = stripped
            chunks.append(stripped)
        elif titled and kind == "experience" and heading:
            chunks.append(f"{heading}\n{stripped}")
        else:
            chunks.append(stripped)
    return chunks


def chunks_of(strategy: str, text: str) -> list[str]:
    """Cut a text with one of the strategies."""
    if strategy in WINDOWS:
        return fixed(text, *WINDOWS[strategy])
    if strategy == "section":
        return by_section(text)
    if strategy == "item":
        return by_item(text)
    if strategy == "item_title":
        return by_item(text, titled=True)
    raise ValueError(f"unknown strategy {strategy}")
