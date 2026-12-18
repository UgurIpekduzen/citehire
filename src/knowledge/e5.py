"""Embed text with multilingual-e5-small, run by ONNX on the processor.

The model finds the lines of a long CV that bear on a requirement
(`src/knowledge/retrieval.py`). It runs in the API's own process, so the
model server keeps the language model loaded: with the earlier embedding
model, which the server ran, every long CV made it swap the language model
out and back (`eval/results/embed_swap.md`).

The files come from the model's repository at a pinned revision
(`config.EMBED_REVISION`) and are checked by sha256 before use
(`config.EMBED_FILES`); a file that does not match is deleted and never
loaded, as the weights are a binary format of someone else's making. They
are fetched only when a person starts the download (`POST /models/embedding/
pull` or `task pull-model`), never by a request that reads a CV.

What this does not do: embed in batches (each text runs alone, which keeps
the vectors the same as those measured), use the graphics card, or know any
language but the text it is given (the measures cover English).
"""

import hashlib
import threading
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path

import config

MODEL_FILE = "onnx/model.onnx"
TOKENIZER_FILE = "tokenizer.json"
CHUNK = 1 << 20


class EmbedError(Exception):
    """The retrieval model is missing, damaged or failed to run."""


def url_of(name: str) -> str:
    """Return the address of one file at the pinned revision."""
    return (
        f"https://huggingface.co/{config.EMBED_REPOSITORY}/resolve/"
        f"{config.EMBED_REVISION}/{name}"
    )


def sha256_of(path: Path) -> str:
    """Return the sha256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def is_ready(folder: Path | None = None) -> bool:
    """Tell whether every file is there with its pinned size.

    The hash is checked when the files are fetched and when the model is
    loaded, not on each call of this check (it reads 470 MB).
    """
    base = folder or config.EMBED_DIR
    return all(
        (base / name).is_file() and (base / name).stat().st_size == size
        for name, (_, size) in config.EMBED_FILES.items()
    )


Open = Callable[[str], object]


def fetch(
    folder: Path | None = None, opener: Open | None = None
) -> Iterator[dict]:
    """Fetch the missing files and yield progress lines.

    Each line has `digest` (the file's name), `total` and `completed` bytes;
    the last is `{"status": "success"}`. A file whose bytes do not match the
    pinned sha256 is deleted and raises `EmbedError`.

    Args:
        folder: Where the files go; `config.EMBED_DIR` when None.
        opener: Opens an address and gives a readable response; replaced in
            tests.
    """
    base = folder or config.EMBED_DIR
    opener = opener or urllib.request.urlopen
    for name, (want, size) in config.EMBED_FILES.items():
        target = base / name
        if target.is_file() and target.stat().st_size == size:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        digest, done = hashlib.sha256(), 0
        with opener(url_of(name)) as response, part.open("wb") as out:
            while block := response.read(CHUNK):  # type: ignore[attr-defined]
                out.write(block)
                digest.update(block)
                done += len(block)
                yield {"digest": name, "total": size, "completed": done}
        if digest.hexdigest() != want:
            part.unlink(missing_ok=True)
            raise EmbedError(f"{name} does not match its pinned hash")
        part.replace(target)
    yield {"status": "success"}


class Embedder:
    """The loaded model; made once, used by any thread."""

    def __init__(self, folder: Path | None = None) -> None:
        """Load the model and its tokenizer, checking the hashes first.

        Raises:
            EmbedError: If a file is missing or does not match its hash.
        """
        base = folder or config.EMBED_DIR
        for name, (want, _) in config.EMBED_FILES.items():
            path = base / name
            if not path.is_file():
                raise EmbedError("the retrieval model is not downloaded")
            if sha256_of(path) != want:
                raise EmbedError(f"{name} does not match its pinned hash")
        import onnxruntime
        from tokenizers import Tokenizer

        self.session = onnxruntime.InferenceSession(
            str(base / MODEL_FILE), providers=["CPUExecutionProvider"]
        )
        self.tokenizer = Tokenizer.from_file(str(base / TOKENIZER_FILE))
        self.tokenizer.enable_truncation(max_length=config.EMBED_MAX_TOKENS)
        self.tokenizer.enable_padding()
        self.inputs = {i.name for i in self.session.get_inputs()}

    def vector(self, text: str) -> list[float]:
        """Return the unit vector of one text (mean of the token vectors)."""
        import numpy

        found = self.tokenizer.encode(text)
        mask = numpy.array([found.attention_mask], dtype="int64")
        feed = {
            "input_ids": numpy.array([found.ids], dtype="int64"),
            "attention_mask": mask,
            "token_type_ids": numpy.zeros((1, len(found.ids)), "int64"),
        }
        feed = {k: v for k, v in feed.items() if k in self.inputs}
        hidden = self.session.run(None, feed)[0][0]
        weights = mask[0][:, None]
        mean = (hidden * weights).sum(axis=0) / weights.sum()
        length = float((mean * mean).sum()) ** 0.5
        return [float(x) for x in (mean / length if length else mean)]


_LOCK = threading.Lock()
_LOADED: dict[Path, Embedder] = {}


def loaded() -> Embedder:
    """Return the shared embedder, loading it on the first call.

    Raises:
        EmbedError: If the model is not downloaded or is damaged.
    """
    base = config.EMBED_DIR
    with _LOCK:
        if base not in _LOADED:
            _LOADED[base] = Embedder(base)
        return _LOADED[base]


def embed(texts: list[str]) -> list[list[float]]:
    """Embed texts (already carrying their prefix), one unit vector each.

    Raises:
        EmbedError: If the model is not usable.
    """
    model = loaded()
    try:
        return [model.vector(text) for text in texts]
    except Exception as error:  # onnxruntime raises its own types
        raise EmbedError(
            f"the model did not run: {type(error).__name__}"
        ) from error
