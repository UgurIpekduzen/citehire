"""Pick the lines of a long CV that bear on a requirement.

A CV that does not fit the model's window cannot be judged whole. Here it is
cut into lines, each bullet carrying the heading of its job (the employer
and the dates), the lines are embedded with `config.EMBED_MODEL`, and for
each requirement the nearest lines are taken until `config.RETRIEVAL_
BUDGET_CHARS` characters are held. The judgement reads only those, in the
order of the CV. This was the best way of cutting on the made-up CVs of
`eval/results/chunk_retrieval.md`.

What this does not do: judge anything, check a quote (the quote is checked
against the whole CV by `requirement_match.check`), count years (counted
in code on the whole CV) or decide that a CV is too long (`requirement_
match.too_long`). A line is found by meaning, so a requirement the CV words
very differently can be missed; the judgement then answers unknown. The
model that embeds runs on the processor and is loaded on the first call of
a CV, which makes the server swap models.
"""

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

import config
from src import sections
from src.knowledge import ollama

Embed = Callable[[list[str]], list[list[float]]]
DATE = re.compile(r"\b(?:19|20)\d{2}\b|present|günümüz", re.IGNORECASE)
BULLET = re.compile(r"^\s*[-•*o›–]\s")
BATCH = 64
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
    """Embed texts with the local model, a batch at a time.

    Raises:
        RetrievalError: If the server cannot be reached or answers badly
            (the model not pulled included).
    """
    vectors: list[list[float]] = []
    for start in range(0, len(texts), BATCH):
        body = json.dumps(
            {
                "model": config.EMBED_MODEL,
                "input": texts[start : start + BATCH],
                # On the processor: see config.EMBED_MODEL. Not kept, so the
                # server is free to load the language model again.
                "options": {"num_gpu": 0},
                "keep_alive": 0,
            }
        ).encode()
        request = urllib.request.Request(
            f"{config.OLLAMA_URL}/api/embed",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(
                request, timeout=ollama.REQUEST_TIMEOUT_SECONDS
            ) as response:
                answer = json.loads(response.read())
            vectors += [unit(v) for v in answer["embeddings"]]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise RetrievalError(
                f"the model that finds the parts of a CV did not answer: "
                f"{type(error).__name__}"
            ) from error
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
    vectors = embedder([p.text() for p in found] + list(queries))
    lines, asked = vectors[: len(found)], vectors[len(found) :]
    size = config.RETRIEVAL_BUDGET_CHARS if budget is None else budget
    return [shown(chosen(found, lines, q, size)) for q in asked]
