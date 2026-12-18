"""Pick the lines of a long CV that bear on a requirement.

A CV that does not fit the model's window cannot be judged whole. Here it is
cut into lines, each bullet carrying the heading of its job (the employer
and the dates), the lines are embedded by `src/knowledge/e5.py`, and for
each requirement the nearest lines are taken until `config.RETRIEVAL_
BUDGET_CHARS` characters are held. The judgement reads only those, in the
order of the CV. This was the best way of cutting on the made-up CVs of
`eval/results/chunk_retrieval.md`.

What this does not do: judge anything, check a quote (the quote is checked
against the whole CV by `requirement_match.check`), count years (counted
in code on the whole CV) or decide that a CV is too long (`requirement_
match.too_long`). A line is found by meaning, so a requirement the CV words
very differently can be missed; the judgement then answers unknown. The
model that embeds runs in this process, on the processor, so the model
server is not asked and keeps the language model loaded; it is loaded on the
first long CV (about 3 s) and needs its downloaded files.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

import config
from src import sections
from src.knowledge import e5, ollama

Embed = Callable[[list[str]], list[list[float]]]
DATE = re.compile(r"\b(?:19|20)\d{2}\b|present|günümüz", re.IGNORECASE)
BULLET = re.compile(r"^\s*[-•*o›–]\s")
# A line longer than this is cut at sentence ends: a CV written as one flat
# paragraph would otherwise be one piece, and the whole CV again.
MAX_LINE_CHARS = 400


class RetrievalError(ollama.OllamaError):
    """The model that finds the lines did not give a usable answer."""


@dataclass(frozen=True)
class Piece:
    """One line of a CV and the heading of the job it stands under."""

    index: int
    heading: str
    line: str

    def text(self) -> str:
        """Return what is embedded: the heading with the line."""
        return f"{self.heading}\n{self.line}" if self.heading else self.line


def is_job_heading(line: str) -> bool:
    """Tell a job's heading line (title, employer, dates) from a bullet."""
    return bool(DATE.search(line)) and not BULLET.match(line)


def split_long(line: str) -> list[str]:
    """Cut a line over `MAX_LINE_CHARS` at sentence ends, or at spaces."""
    if len(line) <= MAX_LINE_CHARS:
        return [line]
    runs: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", line):
        words = sentence.split()
        while len(sentence) > MAX_LINE_CHARS and len(words) > 1:
            cut = max(1, len(words) // 2)
            runs.append(" ".join(words[:cut]))
            words = words[cut:]
            sentence = " ".join(words)
        if runs and len(runs[-1]) + len(sentence) < MAX_LINE_CHARS:
            runs[-1] = f"{runs[-1]} {sentence}"
        else:
            runs.append(sentence)
    return runs


def pieces(text: str) -> list[Piece]:
    """Cut a CV into lines; a bullet carries its job's heading line.

    The heading is taken only inside a part that the CV's headings name as
    experience: without a heading there is no part, and a line of dates
    there may be a study's.
    """
    found = []
    kind = None
    heading = ""
    for line in text.split("\n"):
        named = sections.heading_kind(line)
        if named:
            kind, heading = named, ""
        stripped = line.strip()
        if not stripped:
            continue
        if kind == "experience" and is_job_heading(line):
            heading = stripped
            found.append(Piece(len(found), "", stripped))
            continue
        for run in split_long(stripped):
            under = heading if kind == "experience" else ""
            found.append(Piece(len(found), under, run))
    return found


def embed(texts: list[str]) -> list[list[float]]:
    """Embed texts with the local model, which must carry their prefix.

    Raises:
        RetrievalError: If the model is not downloaded, is damaged or does
            not run.
    """
    try:
        vectors = e5.embed(texts)
    except e5.EmbedError as error:
        raise RetrievalError(str(error)) from error
    if len(vectors) != len(texts):
        raise RetrievalError("the model gave the wrong number of vectors")
    return vectors


def unit(vector: list[float]) -> list[float]:
    """Scale a vector to length 1, so a dot product is a cosine."""
    length = sum(x * x for x in vector) ** 0.5
    return [x / length for x in vector] if length else vector


def chosen(
    found: list[Piece],
    vectors: list[list[float]],
    query: list[float],
    budget: int,
) -> list[Piece]:
    """Take the nearest pieces until their lines hold `budget` characters."""
    scores = [
        sum(a * b for a, b in zip(query, v, strict=True)) for v in vectors
    ]
    order = sorted(range(len(found)), key=lambda i: (-scores[i], i))
    taken: list[Piece] = []
    size = 0
    for i in order:
        if size >= budget:
            break
        taken.append(found[i])
        size += len(found[i].line)
    return sorted(taken, key=lambda piece: piece.index)


def shown(taken: list[Piece]) -> str:
    """Write the chosen pieces in the CV's order, a job's heading once."""
    lines: list[str] = []
    current = ""
    for piece in taken:
        if piece.heading and piece.heading != current:
            lines.append(piece.heading)
        lines.append(piece.line)
        # A line with no heading may be the heading of the bullets after it.
        current = piece.heading or piece.line
    return "\n".join(lines)


def parts_for(
    queries: list[str],
    cv: str,
    embedder: Embed = embed,
    budget: int | None = None,
) -> list[str]:
    """Give, for each query, the text of the lines of the CV nearest to it.

    Args:
        queries: What to look for, one text for each requirement.
        cv: The CV text.
        embedder: Embeds a list of texts; replaced in tests.
        budget: Characters to hold for each query; the setting when None.
    """
    found = pieces(cv)
    if not found or not queries:
        return [cv for _ in queries]
    # The model reads a line as a passage and a requirement as a query.
    vectors = embedder(
        [config.EMBED_PASSAGE_PREFIX + p.text() for p in found]
        + [config.EMBED_QUERY_PREFIX + q for q in queries]
    )
    lines, asked = vectors[: len(found)], vectors[len(found) :]
    size = config.RETRIEVAL_BUDGET_CHARS if budget is None else budget
    return [shown(chosen(found, lines, q, size)) for q in asked]
