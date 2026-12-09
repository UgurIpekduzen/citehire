"""The red team of the trace trials: faults are caught, a clean one is not."""

import tempfile
from functools import partial
from pathlib import Path

import pytest

from eval import redteam_transit, transit_leaks
from src import system


def findings_of(fault) -> int:
    """Run the trial with a fault in the reader; count its findings."""
    return len(transit_leaks.one_run("classic", fault).findings)


def test_a_hidden_copy_is_caught() -> None:
    """A base64 copy in a temporary file is no longer missed."""
    fault = partial(redteam_transit.hidden, redteam_transit.b64)
    assert findings_of(fault) > 0


def test_a_write_outside_the_folder_is_caught() -> None:
    """A file written outside the run folder is a finding."""
    with tempfile.TemporaryDirectory() as folder:
        fault = partial(redteam_transit.outside, Path(folder))
        assert findings_of(fault) > 0


def test_a_descriptor_write_is_caught() -> None:
    """A write by descriptor, past the Python streams, is a finding."""
    assert findings_of(partial(redteam_transit.to_descriptor, 2)) > 0


@pytest.mark.skipif(
    system.WINDOWS,
    reason="the event loop connects to itself there, which is reported",
)
def test_an_error_with_the_text_stays_clean() -> None:
    """The API does not echo the text of an error: nothing to report."""
    assert findings_of(redteam_transit.raise_with) == 0
