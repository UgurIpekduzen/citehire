"""The ablation of the embedding: does it add anything to BM25 and coverage?

The question, from the planning document (Ek A, "Skorlama (b)"): do a
multilingual embedding and reciprocal rank fusion (RRF) beat BM25, and do
they change the ranking the program makes from the requirement judgements?
If not, the embedding, the fusion and a vector store are dropped.

Two candidates are measured on the dev side of the golden set (the held-out
side is not read): `bge-m3` (through Ollama) and `multilingual-e5-small`
(ONNX on the CPU). Each ranks the dev ranking postings in three ways:

- alone: the cosine of the posting and each CV;
- fused: RRF of the BM25 order and the embedding order;
- with coverage: the program's coverage score plus a share of the cosine,
  the way BM25 was tried in `eval/run_ranking.py`.

Rule for the decision, fixed before the first run (2026-11-19): an
embedding stays only if (1) alone or fused it beats BM25 by at least
MARGIN of nDCG@5, and (2) with coverage, at some share, it beats coverage
alone by at least MARGIN. With the tool near 0.97 on the dev side, a second
condition is hard to meet on purpose: the embedding has to earn a place
beside the judgement, not only beside BM25. A vector store stays only if
the embedding stays and brute-force search is too slow for a pool of the
size the program meets (timed here on random vectors).

What this does not do: it does not read the held-out side, does not compare
Chroma or sqlite-vec by running them (only brute-force search is timed, so
a store is judged by whether it is needed at all), and the measure is
English text on a small set. The coverage scores come from the same model
judgements as the ranking tool and are saved, so the fusion grid costs no
model time.

Run `uv run --group embedding python -m eval.ablation_embedding run`
(needs `task up` and the model `bge-m3` in Ollama), then `report`.
"""

import argparse
import hashlib
import json
import statistics
import sys
import time
import urllib.request
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import config
from eval import golden, metrics, run_eval
from src.knowledge import bm25, job_posting, ranking, requirement_match
from src.knowledge.ranking import Candidate

RESULTS = Path(__file__).parent / "results"
RUNS_PATH = RESULTS / "ablation_embedding_dev.json"
REPORT_PATH = RESULTS / "ablation_embedding.md"
# The coverage of each (posting, CV) pair, kept so that a stopped or failed
# run does not judge the pools again (about seven minutes of model time).
COVERAGE_PATH = RESULTS / "ablation_embedding_coverage.json"
E5_REPOSITORY = "intfloat/multilingual-e5-small"
OLLAMA_MODEL = "bge-m3"
MODELS = (OLLAMA_MODEL, E5_REPOSITORY)
SHARES = (0.25, 0.5)
RRF_K = 60
MARGIN = 0.02
SHUFFLES = 100
# The sizes of the pool timed with random vectors (the dev pools are about
# ten CVs; a recruiter's pool is in the hundreds or low thousands).
POOL_SIZES = (10, 100, 1000, 10000, 100000)
MAX_TOKENS = 512


def unit(vector: list[float]) -> list[float]:
    """Scale a vector to length 1, so a dot product is a cosine."""
    length = sum(x * x for x in vector) ** 0.5
    return [x / length for x in vector] if length else vector


class OllamaEmbedder:
    """Embeds text with a model of the local Ollama server."""

    name = OLLAMA_MODEL

    def embed(self, texts: list[str], kind: str) -> list[list[float]]:
        """Return one unit vector per text; `kind` is not used here."""
        # On the GPU the server returned NaN for some short texts that came
        # after a long one (HTTP 500, "unsupported value: NaN", seen on
        # 2026-11-19 for 24 of the dev texts); on the CPU the same texts
        # embed, so the model runs there.
        body = json.dumps(
            {
                "model": self.name,
                "input": texts,
                "options": {"num_gpu": 0},
            }
        ).encode()
        request = urllib.request.Request(
            f"{config.OLLAMA_URL}/api/embed",
            data=body,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            data = json.loads(response.read())
        return [unit(v) for v in data["embeddings"]]


class OnnxEmbedder:
    """Embeds text with multilingual-e5-small, run by ONNX on the CPU."""

    name = E5_REPOSITORY

    def __init__(self) -> None:
        """Download (once) and load the model and its tokenizer."""
        import onnxruntime
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        model = hf_hub_download(E5_REPOSITORY, "onnx/model.onnx")
        tokenizer = hf_hub_download(E5_REPOSITORY, "tokenizer.json")
        self.session = onnxruntime.InferenceSession(
            model, providers=["CPUExecutionProvider"]
        )
        self.tokenizer = Tokenizer.from_file(tokenizer)
        self.tokenizer.enable_truncation(max_length=MAX_TOKENS)
        self.tokenizer.enable_padding()
        self.inputs = {i.name for i in self.session.get_inputs()}

    def embed(self, texts: list[str], kind: str) -> list[list[float]]:
        """Return one unit vector per text.

        E5 models are trained with the prefixes "query: " and "passage: ";
        without them the vectors are worse, so the posting is a query and
        the CVs are passages.
        """
        import numpy

        prefix = "query: " if kind == "query" else "passage: "
        vectors = []
        for text in texts:
            found = self.tokenizer.encode(prefix + text)
            feed = {
                "input_ids": numpy.array([found.ids], dtype="int64"),
                "attention_mask": numpy.array(
                    [found.attention_mask], dtype="int64"
                ),
                "token_type_ids": numpy.zeros((1, len(found.ids)), "int64"),
            }
            feed = {k: v for k, v in feed.items() if k in self.inputs}
            hidden = self.session.run(None, feed)[0][0]
            mask = numpy.array(found.attention_mask)[:, None]
            mean = (hidden * mask).sum(axis=0) / mask.sum()
            vectors.append(unit([float(x) for x in mean]))
        return vectors


def make_embedder(name: str) -> OllamaEmbedder | OnnxEmbedder:
    """Make the embedder of a model name."""
    return OllamaEmbedder() if name == OLLAMA_MODEL else OnnxEmbedder()


class Vectors:
    """Embeds each text once and remembers it, with the seconds spent."""

    def __init__(self, embedder: OllamaEmbedder | OnnxEmbedder) -> None:
        """Start with no vectors."""
        self.embedder = embedder
        self.memory: dict[tuple[str, str], list[float]] = {}
        self.seconds = 0.0
        self.texts = 0

    def get(self, text: str, kind: str) -> list[float]:
        """Return the vector of a text, embedding it the first time."""
        key = (kind, text)
        if key not in self.memory:
            started = time.perf_counter()
            self.memory[key] = self.embedder.embed([text], kind)[0]
            self.seconds += time.perf_counter() - started
            self.texts += 1
        return self.memory[key]

    def cosines(self, posting: str, cvs: list[str]) -> list[float]:
        """Return the cosine of the posting and each CV."""
        query = self.get(posting, "query")
        return [
            sum(
                a * b
                for a, b in zip(query, self.get(cv, "passage"), strict=True)
            )
            for cv in cvs
        ]


def rrf(*orders: list[float]) -> list[float]:
    """Fuse score lists by reciprocal rank: the sum of 1 / (k + rank)."""
    fused = [0.0] * len(orders[0])
    for scores in orders:
        for rank, index in enumerate(metrics.order_by_score(scores), 1):
            fused[index] += 1 / (RRF_K + rank)
    return fused


def alone(vectors: Vectors, posting: str, cvs: list[str]) -> list[float]:
    """Rank by the embedding's cosine alone."""
    return vectors.cosines(posting, cvs)


def fused(vectors: Vectors, posting: str, cvs: list[str]) -> list[float]:
    """Rank by RRF of BM25 and the embedding."""
    return rrf(bm25.score(posting, cvs), vectors.cosines(posting, cvs))


def key_of(posting: str, cv: str) -> str:
    """Name a (posting, CV) pair without keeping the text."""
    return hashlib.sha256(f"{posting}\n--\n{cv}".encode()).hexdigest()[:16]


def with_coverage(
    table: dict[str, float],
    vectors: Vectors | None,
    share: float,
    posting: str,
    cvs: list[str],
) -> list[float]:
    """Score by saved coverage plus a share of the scaled similarity.

    The similarity is the embedding's cosine, or BM25 when `vectors` is
    None, divided by the best in the pool like `ranking.similarities`.
    """
    cover = [table[key_of(posting, cv)] for cv in cvs]
    if share == 0:
        return cover
    if vectors is None:
        similar = ranking.similarities(posting, cvs)
    else:
        raw = vectors.cosines(posting, cvs)
        best = max(raw)
        similar = [x / best if best > 0 else 0.0 for x in raw]
    return [
        (1 - share) * c + share * s
        for c, s in zip(cover, similar, strict=True)
    ]


def coverage_table(examples: list[golden.RankingExample]) -> dict[str, float]:
    """Judge every CV of the dev pools once and keep its coverage.

    Uses the same extraction and judgement as the ranking tool (plain
    weights), so the scores are the tool's own. Needs the model server.
    """
    table: dict[str, float] = {}
    for number, example in enumerate(examples, 1):
        found = list(job_posting.extract(example.posting_text).requirements)
        pool = [
            Candidate(f"C-{i}", c.cv_text or "")
            for i, c in enumerate(example.candidates)
        ]
        ranked = ranking.rank_pool(
            example.posting_text, found, pool, requirement_match.judge_each
        )
        by_name = {r.pseudonym: r.coverage for r in ranked}
        for candidate in pool:
            key = key_of(example.posting_text, candidate.content)
            table[key] = by_name[candidate.pseudonym]
        print(f"  coverage {number}/{len(examples)}", end="\r", flush=True)
    return table


def per_posting(
    ranker: run_eval.Ranker, examples: list[golden.RankingExample]
) -> dict[str, dict[str, float]]:
    """Mean of each metric over shuffles, one value per posting.

    The keys are `ndcg` and `P@k` and `R@k` for each cut-off of
    `run_eval.CUTOFFS`; the grade that counts as relevant is
    `metrics.RELEVANT_GRADE`.
    """
    found: dict[str, dict[str, list[float]]] = {}
    for seed in range(SHUFFLES):
        for result in run_eval.evaluate(ranker, examples, seed):
            row = {"ndcg": result.ndcg}
            for k in run_eval.CUTOFFS:
                row[f"P@{k}"] = result.precision_at[k]
                row[f"R@{k}"] = result.recall_at[k]
            for name, value in row.items():
                found.setdefault(name, {}).setdefault(
                    result.example_id, []
                ).append(value)
    return {
        name: {
            example: statistics.mean(values)
            for example, values in by_example.items()
        }
        for name, by_example in found.items()
    }


def search_seconds(size: int, dimension: int = 1024) -> float:
    """Time one brute-force cosine search over random unit vectors."""
    import numpy

    rng = numpy.random.default_rng(0)
    matrix = rng.standard_normal((size, dimension)).astype("float32")
    matrix /= numpy.linalg.norm(matrix, axis=1, keepdims=True)
    query = matrix[0]
    started = time.perf_counter()
    for _ in range(5):
        numpy.argsort(-(matrix @ query))[:5]
    return (time.perf_counter() - started) / 5


@dataclass(frozen=True)
class Setting:
    """One ranker of the table: its name and how to build it."""

    name: str
    model: str | None
    kind: str  # "bm25", "alone", "fused", "coverage", "coverage+bm25"
    share: float = 0.0


def settings() -> list[Setting]:
    """List every ranker the table shows, references first."""
    rows = [Setting("BM25", None, "bm25"), Setting("coverage", None, "plain")]
    for share in SHARES:
        rows.append(
            Setting(f"coverage + {share} BM25", None, "coverage+bm25", share)
        )
    for model in MODELS:
        rows.append(Setting(f"{model} alone", model, "alone"))
        rows.append(Setting(f"{model} + BM25, RRF", model, "fused"))
        for share in SHARES:
            rows.append(
                Setting(
                    f"coverage + {share} {model}", model, "coverage", share
                )
            )
    return rows


def build_ranker(
    setting: Setting,
    vectors: dict[str, Vectors],
    table: dict[str, float],
) -> run_eval.Ranker:
    """Make the ranker function of a setting."""
    if setting.kind == "bm25":
        return bm25.score
    if setting.kind == "plain":
        return partial(with_coverage, table, None, 0.0)
    if setting.kind == "coverage+bm25":
        return partial(with_coverage, table, None, setting.share)
    own = vectors[setting.model or ""]
    if setting.kind == "alone":
        return partial(alone, own)
    if setting.kind == "fused":
        return partial(fused, own)
    return partial(with_coverage, table, own, setting.share)


def run_all() -> int:
    """Embed, judge, score every setting and keep the results."""
    examples = run_eval.ranking_examples(golden.load(), "dev")
    print(f"dev side, {len(examples)} postings, {SHUFFLES} shuffles")
    if COVERAGE_PATH.exists():
        table = json.loads(COVERAGE_PATH.read_text(encoding="utf-8"))
    else:
        table = coverage_table(examples)
        COVERAGE_PATH.write_text(json.dumps(table) + "\n", encoding="utf-8")
    vectors = {m: Vectors(make_embedder(m)) for m in MODELS}
    results = {}
    for setting in settings():
        ranker = build_ranker(setting, vectors, table)
        measured = per_posting(ranker, examples)
        values = measured["ndcg"]
        results[setting.name] = {
            "values": values,
            "mean": statistics.mean(values.values()),
            "at_k": {
                name: found
                for name, found in measured.items()
                if name != "ndcg"
            },
        }
        print(f"  {setting.name}: {results[setting.name]['mean']:.3f}")
    record = {
        "side": "dev",
        "shuffles": SHUFFLES,
        "settings": results,
        "embedding": {
            m: {"seconds": v.seconds, "texts": v.texts}
            for m, v in vectors.items()
        },
        "search": {str(n): search_seconds(n) for n in POOL_SIZES},
        "pool_sizes": [len(e.candidates) for e in examples],
        "relevant": [
            sum(c.relevance >= metrics.RELEVANT_GRADE for c in e.candidates)
            for e in examples
        ],
    }
    RUNS_PATH.write_text(json.dumps(record, indent=1) + "\n", "utf-8")
    return 0


def summary_of(values: dict[str, float]) -> str:
    """Write the mean of per-posting values with n and its spread."""
    s = metrics.summarize(list(values.values()))
    label = "95% CI" if s.kind == "ci" else "range"
    return f"{s.mean:.3f} (n={s.n}, {label} {s.low:.3f}-{s.high:.3f})"


def cell_of(values: dict[str, float]) -> str:
    """Write the mean of per-posting values with its spread, no n."""
    s = metrics.summarize(list(values.values()))
    return f"{s.mean:.3f} ({s.low:.3f}-{s.high:.3f})"


def cutoff_tables(record: dict) -> list[str]:
    """Write the precision and recall tables and the order of the rankers.

    The rankers are ordered by each metric (1 is best) so that a metric
    that decides differently from nDCG@5 is visible without reading
    every cell. Empty when the saved run has no cut-off values.
    """
    found = record["settings"]
    first = next(iter(found.values()))
    if "at_k" not in first:
        return []
    cuts = run_eval.CUTOFFS
    n = len(first["values"])
    lines = [
        "",
        "## Precision and recall at k",
        "",
        f"Relevant means grade {metrics.RELEVANT_GRADE} or more (3 meets "
        "every required skill, 2 misses one). Each cell is the mean over "
        f"the postings (n={n}) and, in brackets, its "
        f"{'95% interval' if n >= metrics.MIN_FOR_INTERVAL else 'range'}. "
        "Precision is divided by k even when the pool is smaller, so a "
        "short pool cannot score higher than a long one; recall is 1 for "
        "every ranker when k is not smaller than the pool.",
        "",
        "| Ranker | "
        + " | ".join(f"P@{k}" for k in cuts)
        + " | "
        + " | ".join(f"R@{k}" for k in cuts)
        + " |",
        "|---|" + "---|" * (2 * len(cuts)),
    ]
    for name, row in found.items():
        cells = [cell_of(row["at_k"][f"P@{k}"]) for k in cuts]
        cells += [cell_of(row["at_k"][f"R@{k}"]) for k in cuts]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    sizes, relevant = record["pool_sizes"], record["relevant"]
    for k in cuts:
        short = sum(size <= k for size in sizes)
        lines.append("")
        lines.append(
            f"- At k={k} the pool is not larger than k in {short} of "
            f"{len(sizes)} postings"
            + (", where recall is 1 by construction." if short else ".")
        )
    lines.append(
        f"- Relevant candidates per pool: {min(relevant)} to {max(relevant)}."
    )
    for k in cuts:
        best_p = statistics.mean(min(r, k) / k for r in relevant)
        best_r = statistics.mean(min(r, k) / r for r in relevant)
        lines.append(
            f"- The best possible order gives P@{k} {best_p:.3f} and "
            f"R@{k} {best_r:.3f}."
        )
    names = ["nDCG@5"] + [f"P@{k}" for k in cuts] + [f"R@{k}" for k in cuts]
    means = {
        name: {
            "nDCG@5": row["mean"],
            **{m: statistics.mean(v.values()) for m, v in row["at_k"].items()},
        }
        for name, row in found.items()
    }
    lines += [
        "",
        "Rank of each ranker by metric (1 is best; rankers within "
        f"{MARGIN / 4:.3f} of each other share a rank):",
        "",
        "| Ranker | " + " | ".join(names) + " |",
        "|---|" + "---|" * len(names),
    ]
    ranks: dict[str, dict[str, int]] = {name: {} for name in found}
    for metric in names:
        for name in found:
            ahead = sum(
                means[other][metric] > means[name][metric] + MARGIN / 4
                for other in found
            )
            ranks[name][metric] = ahead + 1
    for name in found:
        lines.append(
            f"| {name} | "
            + " | ".join(str(ranks[name][m]) for m in names)
            + " |"
        )
    return lines


def wins(a: dict[str, float], b: dict[str, float]) -> str:
    """Count the postings where a is better, equal and worse than b."""
    pairs = [(a[k], b[k]) for k in a]
    better = sum(x > y + 0.005 for x, y in pairs)
    worse = sum(y > x + 0.005 for x, y in pairs)
    return (
        f"{better} better, {len(pairs) - better - worse} same, {worse} worse"
    )


def decision(record: dict) -> dict[str, dict]:
    """Apply the fixed rule to each model and return the verdicts."""
    found = record["settings"]
    base = found["BM25"]["mean"]
    plain = found["coverage"]["mean"]
    out = {}
    for model in MODELS:
        own = {
            "alone": found[f"{model} alone"]["mean"],
            "fused": found[f"{model} + BM25, RRF"]["mean"],
        }
        shared = {
            share: found[f"coverage + {share} {model}"]["mean"]
            for share in SHARES
        }
        beats_bm25 = max(own.values()) - base >= MARGIN
        beats_plain = max(shared.values()) - plain >= MARGIN
        out[model] = {
            "beats_bm25": beats_bm25,
            "beats_coverage": beats_plain,
            "stays": beats_bm25 and beats_plain,
        }
    return out


def report() -> str:
    """Write the report from the saved measurement and return its text."""
    record = json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    found = record["settings"]
    verdicts = decision(record)
    base, plain = found["BM25"]["values"], found["coverage"]["values"]
    lines = [
        "# Ablation of the embedding and the vector store",
        "",
        f"Dev side, {len(base)} ranking postings, {record['shuffles']} "
        "shuffles of each pool (the golden set lists candidates best first; "
        "the order is shuffled so that ties do not favour it). nDCG@5 is "
        "averaged over the shuffles of a posting, then over the postings. "
        "The held-out side was not read. Command: "
        "`uv run --group embedding python -m eval.ablation_embedding run`.",
        "",
        "| Ranker | nDCG@5 | Against BM25 | Against coverage |",
        "|---|---|---|---|",
    ]
    for name, row in found.items():
        lines.append(
            f"| {name} | {summary_of(row['values'])} | "
            f"{'' if name == 'BM25' else wins(row['values'], base)} | "
            f"{'' if name == 'coverage' else wins(row['values'], plain)} |"
        )
    lines += cutoff_tables(record)
    lines += ["", "## Time", ""]
    for model, info in record["embedding"].items():
        lines.append(
            f"- {model}: {info['texts']} texts embedded in "
            f"{info['seconds']:.1f} s ({info['seconds'] / info['texts']:.2f} "
            "s a text)."
        )
    sizes = record["pool_sizes"]
    lines += [
        "",
        "Brute-force cosine search over random 1024-dimension vectors, one "
        "query:",
        "",
        "| Vectors | Seconds |",
        "|---|---|",
        *[f"| {n} | {s:.4f} |" for n, s in record["search"].items()],
        "",
        f"The dev pools hold {min(sizes)} to {max(sizes)} CVs.",
        "",
        "## Decision (rule fixed before the first run)",
        "",
        f"An embedding stays only if alone or fused it beats BM25 by "
        f"{MARGIN} of nDCG@5 and, with coverage at some share, beats "
        f"coverage alone by {MARGIN}.",
        "",
    ]
    for model, verdict in verdicts.items():
        lines.append(
            f"- {model}: beats BM25 {verdict['beats_bm25']}, beats coverage "
            f"{verdict['beats_coverage']}, "
            f"**{'stays' if verdict['stays'] else 'falls'}**."
        )
    lines += [
        "",
        "## Reading",
        "",
        "- Both embeddings are a better similarity than BM25 on this set "
        "(0.87-0.88 against 0.76; better on 9-10 of 13 postings, worse on "
        "1-2). That is the reason to measure them, and it holds.",
        "- RRF is worse than the embedding alone for both models (0.81-0.85 "
        "against 0.87-0.88): fusing with BM25 pulls the order toward the "
        "weaker voice. RRF falls without any margin question.",
        "- Beside the requirement judgement the gain is small. Coverage "
        "alone is 0.979; adding a quarter of the embedding's cosine gives "
        "0.993-0.994, better on 5-6 postings and worse on none. That is "
        "0.014-0.015 of nDCG@5, under the margin of 0.02 fixed in advance, "
        "and the intervals overlap (coverage 0.958-0.995 against "
        "0.982-1.000). The rule therefore says the embeddings fall; the "
        "direction is consistent, the size is not shown to be real at "
        "n=13 with the tool this close to its ceiling.",
        "- Precision and recall at k say the same as nDCG@5 about BM25 "
        "(last on every metric) and almost nothing about the rest: every "
        "interval of the non-BM25 rankers overlaps, at n=13 and at k=3, 5 "
        "and 10. The best possible order scores only P@5 0.877 and P@10 "
        "0.615 here, because pools hold 3 to 9 relevant candidates and "
        "five of 13 are not larger than 10; at those cut-offs the "
        "embeddings and the coverage plus embedding rows sit at that "
        "ceiling, so there is nothing left to tell them apart.",
        "- Where the metrics decide differently from nDCG@5: the embedding "
        "alone reaches the ceiling on P@5 and R@5 (0.877 and 0.779) while "
        "coverage stays under it (0.857 and 0.761), yet the embedding is "
        "eighth on nDCG@5 (0.879 against 0.979). It finds the set of "
        "relevant candidates but puts grade 3 behind grade 2 more often, "
        "and coverage misses a relevant candidate from the top five in "
        "some pool but orders the grades better. P@k and R@k count a "
        "candidate as relevant or not, so they cannot see the order "
        "inside the set. The RRF rows at k=3 (rank 1 on P@3, tenth on "
        "nDCG@5) are the same effect. P@k and R@k at one k order the "
        "rankers alike, because the number of relevant candidates in a "
        "pool does not depend on the ranker.",
        "- So the decision stays on nDCG@5, as fixed before the first "
        "run: it is the only one of the three that reads the order and "
        "the grades, and the only one in which the two embeddings fall "
        "behind coverage. The decision does not change with the new "
        "metrics (coverage + 0.25 bge-m3 is at the ceiling or first on "
        "every one, by less than the intervals).",
        "- A vector store is not needed: a brute-force search over 100,000 "
        "vectors takes 0.05 s, and a pool is far smaller.",
        "- Mixing BM25 into coverage stays worse than coverage alone (0.964 "
        "at a quarter, 0.919 at a half), as chosen in the first ranking "
        "trial.",
        "",
        "## Limits",
        "",
        "- Dev side only, a small set (13 postings, pools of about ten); the "
        "intervals are wide and a difference under the margin is noise.",
        "- English text only (the v1 language decision); bge-m3 and e5 are "
        "multilingual, so this does not test what they were built for.",
        "- bge-m3 ran on the CPU: on the GPU the server returned NaN (HTTP "
        "500) for 24 of the 153 texts, short ones after long ones, on "
        "2026-11-19; the times of the two models are for the CPU.",
        "- The vector stores (Chroma, sqlite-vec) were not run: brute force "
        "was timed, so the store is judged by whether it is needed at all.",
        "- The coverage scores come from one pass of model judgements; the "
        "extraction can differ from run to run.",
        "",
    ]
    text = "\n".join(lines)
    REPORT_PATH.write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    """Run the measurement (`run`) or write the report (`report`)."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "run":
        return run_all()
    print(report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
