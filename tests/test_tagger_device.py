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
