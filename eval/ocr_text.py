"""Compare the text the OCR read with the text a page was drawn from.

Two numbers, both between 0 and 1:

- token F1: how well the words match, as a bag, so a different reading
  order (two columns) does not count as a mistake;
- line recall: the share of the source lines that appear word for word
  (ignoring case and spacing) in the OCR text. This is the number that
  matters for the project: a quote from a CV must be found verbatim in
  the text, or the answer is dropped (src/knowledge/job_posting.py).

Pure functions of two texts; nothing here calls a model.
"""

import re
import unicodedata
from collections import Counter

from src.knowledge.job_posting import normalise

TOKEN = re.compile(r"\w+", re.UNICODE)


def tokens(text: str) -> list[str]:
    """Split a text into lowercase word tokens, punctuation dropped.

    Lowercasing "İ" leaves a combining dot that is not a word character
    and would cut the word in two; the dot is removed.
    """
    folded = unicodedata.normalize("NFC", text.casefold())
    return TOKEN.findall(folded.replace("\u0307", ""))


def token_f1(read: str, source: str) -> float:
    """Return the F1 of the word bags of the read text and the source.

    Returns 1.0 when both are empty and 0.0 when only one of them is.
    """
    got, want = Counter(tokens(read)), Counter(tokens(source))
    if not got and not want:
        return 1.0
    overlap = sum((got & want).values())
    if overlap == 0:
        return 0.0
    precision = overlap / sum(got.values())
    recall = overlap / sum(want.values())
    return 2 * precision * recall / (precision + recall)


def line_recall(read: str, lines: list[str]) -> float:
    """Return the share of source lines found verbatim in the read text."""
    if not lines:
        return 1.0
    haystack = normalise(read)
    return sum(normalise(line) in haystack for line in lines) / len(lines)
