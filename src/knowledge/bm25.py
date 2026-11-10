"""BM25 text similarity between a job posting and a pool of CVs.

This is the reference every other ranking step is compared with
(CLAUDE.md, Evaluation): the posting is the query, the CVs of the pool
are the documents. It scores word overlap only. It does not know that
"Postgres" and "PostgreSQL" mean the same, that a skill was mentioned as
missing, or which requirement is mandatory; the ablation table shows
what the later steps add.

The document statistics come from the pool that is being ranked, because
that is the corpus the application has at ranking time. With a pool of a
few CVs the inverse document frequency is rough; this is a known limit
of the baseline, not something to tune away.

English only: the stemmer and the stop word list are English, as decided
for v1 (Ek A, "Dil").
"""

import bm25s
import Stemmer

LANGUAGE = "english"
STOPWORDS = "en"

# One stemmer is enough for the whole run and is safe to share.
STEMMER = Stemmer.Stemmer(LANGUAGE)


def tokens(texts: list[str]) -> list[list[str]]:
    """Split texts into lower-case stemmed words without stop words."""
    return bm25s.tokenize(
        texts,
        stopwords=STOPWORDS,
        stemmer=STEMMER,
        show_progress=False,
        return_ids=False,
    )


def score(posting: str, cvs: list[str]) -> list[float]:
    """Score each CV of a pool against a posting with BM25.

    Args:
        posting: The job posting text, used as the query.
        cvs: The CV texts of the pool, in any order.

    Returns:
        One score per CV in the given order; higher means more words of
        the posting, weighted by how rare they are in the pool. A CV
        that shares no word with the posting scores 0, and so does every
        CV when the posting has no usable word.
    """
    if not cvs:
        return []
    retriever = bm25s.BM25()
    retriever.index(tokens(cvs), show_progress=False)
    query = tokens([posting])[0]
    if not query:
        # bm25s raises IndexError on an empty query (a posting that holds
        # only stop words or one-letter words); no words, no similarity.
        return [0.0] * len(cvs)
    return [float(value) for value in retriever.get_scores(query)]
