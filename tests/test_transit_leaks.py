"""The trial of traces a CV leaves in transit: clean run, caught control."""

import socket

from eval import transit_leaks


def test_a_cv_leaves_no_trace_in_files_or_logs() -> None:
    """Every rule of the trial is quiet for a normal upload."""
    run = transit_leaks.one_run("classic")
    assert run.status == 200
    assert run.findings == []
    assert run.checked_files >= 2


def test_a_leak_on_purpose_is_caught() -> None:
    """The control writes the text to a temporary file; the trial sees it."""
    run = transit_leaks.one_run("classic", transit_leaks.plain_leak)
    assert run.findings
    assert run.written


def test_only_a_pair_of_its_own_is_not_counted() -> None:
    """A socket pair is no network call; any other connect is one."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        transit_leaks.AUDIT.events.clear()
        transit_leaks.AUDIT.on = True
        try:
            for end in socket.socketpair():
                end.close()
            socket.create_connection(server.getsockname()).close()
        finally:
            transit_leaks.AUDIT.on = False
    seen = [e for e in transit_leaks.AUDIT.events if e == "socket.connect"]
    assert seen == ["socket.connect"]
