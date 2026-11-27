"""The tagger server chooses its device with a plain function.

`tagger/serve.py` imports PyTorch only when it starts, so the function that
picks the device can be tested here, where there is no PyTorch.
"""

import importlib.util
from pathlib import Path

import pytest

SERVE = Path(__file__).resolve().parent.parent / "tagger" / "serve.py"
spec = importlib.util.spec_from_file_location("tagger_serve", SERVE)
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)


def test_auto_takes_the_gpu_when_there_is_one() -> None:
    assert serve.choose_device("auto", True) == "cuda"


def test_auto_falls_back_to_the_processor() -> None:
    assert serve.choose_device("auto", False) == "cpu"


def test_cpu_stays_on_the_processor_with_a_gpu() -> None:
    assert serve.choose_device("cpu", True) == "cpu"


def test_cuda_asked_for_with_no_gpu_is_an_error() -> None:
    with pytest.raises(SystemExit):
        serve.choose_device("cuda", False)


def test_an_unknown_device_is_an_error() -> None:
    with pytest.raises(SystemExit):
        serve.choose_device("tpu", True)


def test_pieces_overlap_and_cover_the_text() -> None:
    text = "x" * 2000
    parts = serve.pieces(text)
    assert parts[0][0] == 0
    assert sum(1 for _ in parts) >= 3
    assert parts[-1][0] + len(parts[-1][1]) == len(text)
    for (start, piece), (next_start, _) in zip(parts, parts[1:], strict=False):
        assert next_start < start + len(piece)


def test_a_piece_starts_and_ends_between_words() -> None:
    """A piece that starts in a word gives the model a fragment, which it
    once took for a name ("nce" of "Science").
    """
    text = "BS in Computer Science, Northwind University\n" * 80
    parts = serve.pieces(text)
    assert len(parts) >= 3
    for start, piece in parts:
        end = start + len(piece)
        assert text[start:end] == piece
        assert start == 0 or text[start - 1].isspace()
        assert end == len(text) or text[end - 1].isspace()


def test_pieces_between_words_still_overlap() -> None:
    text = "alpha beta gamma delta " * 200
    parts = serve.pieces(text)
    for (start, piece), (following, _) in zip(parts, parts[1:], strict=False):
        assert start < following <= start + len(piece) - serve.OVERLAP
