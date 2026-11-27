"""The name tagger as a small server of its own, on the loopback address.

It is run by `task tagger` in the tagger's own environment, apart from the
API: the API never imports PyTorch or the model. A request holds the text of
a CV after the rules of `src/identity/detect.py` have run (identity values
already replaced by placeholders); the answer holds spans (start, end, label,
score) and no text. The server writes nothing: no log of a request, no copy
of a text, no cache.

Each request must carry the token of `data/tagger/token` in `x-tagger-token`;
the server listens on 127.0.0.1 only. A text longer than the model's window
is cut into pieces that overlap, and the spans are given in the offsets of
the whole text.

The model runs on the GPU when there is one and on the processor when there
is not (`--device auto`, the default; `cuda` and `cpu` force one).

What this does not do: decide what to do with a span (the caller cuts it),
or find what the model does not know (a name written as "Last, First").
"""

import argparse
import hmac
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING

# GLiNER is imported when the server starts, not here, so the functions of
# this file can be tested in the project's own environment (which has no
# PyTorch).
if TYPE_CHECKING:
    from gliner import GLiNER

# Labels asked for, as measured (`eval/results/ner_trial.md`): the same
# three for every text. The caller applies the threshold.
LABELS = ["person", "full address", "date of birth"]
# The model reads 384 tokens at a time; pieces of this many characters stay
# well under it, and they overlap so a name on a boundary is not cut in two.
PIECE = 900
OVERLAP = 120
MAX_BODY = 200_000


def choose_device(requested: str, cuda_available: bool) -> str:
    """Return the device to run on: "cuda" or "cpu".

    `auto` takes the GPU when there is one and the processor when there is
    not, so one install serves both kinds of machine. `cuda` asked for by
    name with no GPU is an error and not a silent fall back: a person who
    asked for the GPU wants to know.
    """
    if requested == "cpu":
        return "cpu"
    if requested == "cuda":
        if not cuda_available:
            raise SystemExit("--device cuda was asked for but there is no GPU")
        return "cuda"
    if requested == "auto":
        return "cuda" if cuda_available else "cpu"
    raise SystemExit(f"unknown device: {requested}")


def between_words(text: str, low: int, high: int) -> int:
    """The last place in a stretch where a word starts, else its end."""
    for at in range(high, low, -1):
        if text[at - 1].isspace():
            return at
    return high


def pieces(text: str) -> list[tuple[int, str]]:
    """Cut a text into overlapping pieces, with their start offsets.

    A piece starts and ends between words where the text has a space to cut
    at: a piece that started inside a word gave the model a fragment, which
    it once took for a name. Neighbours share at least `OVERLAP` characters.
    """
    out, start = [], 0
    while start + PIECE < len(text):
        end = between_words(text, start + PIECE // 2, start + PIECE)
        out.append((start, text[start:end]))
        start = between_words(text, start + PIECE // 4, end - OVERLAP)
    if start < len(text):
        out.append((start, text[start:]))
    return out


def tag(model: "GLiNER", text: str) -> list[dict]:
    """Return the spans of a text at the lowest score the caller may want."""
    seen: set[tuple[int, int, str]] = set()
    spans = []
    for offset, piece in pieces(text):
        for found in model.predict_entities(piece, LABELS, threshold=0.5):
            key = (
                found["start"] + offset,
                found["end"] + offset,
                found["label"],
            )
            if key in seen:
                continue
            seen.add(key)
            spans.append(
                {
                    "start": key[0],
                    "end": key[1],
                    "label": found["label"],
                    "score": round(float(found["score"]), 4),
                }
            )
    return spans


class Handler(BaseHTTPRequestHandler):
    """Answers one POST with the spans of the text in its body."""

    model: "GLiNER"
    token = ""

    def do_POST(self) -> None:  # noqa: N802
        """Tag the text of the request when the token is right."""
        given = self.headers.get("x-tagger-token", "")
        if not hmac.compare_digest(given.encode(), self.token.encode()):
            self.send_response(403)
            self.end_headers()
            return
        length = int(self.headers.get("content-length", 0))
        if length > MAX_BODY:
            self.send_response(413)
            self.end_headers()
            return
        text = json.loads(self.rfile.read(length))["text"]
        body = json.dumps({"spans": tag(self.model, text)}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """Log nothing: a request line must not leave a trace of a CV."""


def main() -> int:
    """Load the model and serve."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("--model", default="data/tagger/pii-local")
    cli.add_argument("--token-file", default="data/tagger/token")
    cli.add_argument("--port", type=int, default=8002)
    cli.add_argument(
        "--device", default="auto", choices=("auto", "cuda", "cpu")
    )
    args = cli.parse_args()
    import torch
    from gliner import GLiNER

    device = choose_device(args.device, torch.cuda.is_available())
    Handler.token = Path(args.token_file).read_text(encoding="utf-8").strip()
    # GLiNER loads the weights with weights_only=True: a pickle of anything
    # but tensors is refused.
    Handler.model = GLiNER.from_pretrained(args.model, local_files_only=True)
    Handler.model.to(device)
    Handler.model.eval()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"tagger on 127.0.0.1:{args.port}, device {device}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
