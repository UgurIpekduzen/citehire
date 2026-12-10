"""The approval list in pages: filters, counts, chains and old cancels."""

import dataclasses
import time
from pathlib import Path

import pytest

from src.approval import queue
from src.approval.log import Request
from src.approval.service import EDITED_NOTE
from tests.test_api_m2 import AUTH, Env

DAY = 86_400
NOW = 1_800_000_000.0


def made(
    number: int,
    status: str = "pending",
    *,
    sent_at: float | None = None,
    action: str = "invitation",
    parent: int | None = None,
    pseudonym: str = "C-AAAA0001",
    starts: str = "2027-01-04T09:00:00+00:00",
) -> Request:
    """A request as the log keeps it."""
    return Request(
        number,
        pseudonym,
        action,
        "Recruiter",
        "first interview",
        NOW - DAY,
        status,
        None,
        None,
        None,
        None,
        sent_at,
        starts,
        45,
        "Room 4",
        "en",
        parent,
    )


def cancelled(number: int, ago_days: float) -> list[Request]:
    """An invitation sent and cancelled `ago_days` days before NOW."""
    at = NOW - ago_days * DAY
    return [
        made(number, "approved", sent_at=at - DAY),
        made(
            number + 1,
            "approved",
            sent_at=at,
            action="cancel",
            parent=number,
        ),
    ]


def test_opens_on_waiting_requests() -> None:
    """With nothing asked, the page is what waits for a decision."""
    requests = [made(1, "approved", sent_at=NOW), made(2), made(3, "rejected")]
    page = queue.page(requests, NOW)
    assert page.state == "pending"
    assert [r.id for _, r in page.entries] == [2]
    assert page.counts == {
        "pending": 1,
        "approved": 0,
        "sent": 1,
        "rejected": 1,
        "edited": 0,
    }


def test_opens_on_everything_when_nothing_waits() -> None:
    """No pending and no approved request opens the whole list."""
    page = queue.page([made(1, "rejected")], NOW)
    assert page.state == "all"


@pytest.mark.parametrize(
    ("state", "ids"),
    [
        ("pending", [2]),
        ("approved", [4]),
        ("sent", [1]),
        ("rejected", [3]),
        ("edited", [5]),
        ("all", [2, 4, 1, 3, 5]),
    ],
)
def test_each_filter_keeps_its_group(state: str, ids: list[int]) -> None:
    """A filter keeps its group; all lists the groups in the list's order."""
    requests = [
        made(1, "approved", sent_at=NOW),
        made(2),
        made(3, "rejected"),
        made(4, "approved"),
        dataclasses.replace(made(5, "rejected"), note=EDITED_NOTE.format(6)),
    ]
    page = queue.page(requests, NOW, state=state)
    assert [r.id for _, r in page.entries] == ids
    assert page.total == len(ids)


def test_an_edited_request_is_not_counted_rejected() -> None:
    """A request closed by an edit has a group of its own: nobody turned
    it down, a new request took its place."""
    edited = dataclasses.replace(
        made(1, "rejected"), note=EDITED_NOTE.format(2)
    )
    page = queue.page([edited, made(2), made(3, "rejected")], NOW)
    assert (page.counts["edited"], page.counts["rejected"]) == (1, 1)


def test_waiting_by_meeting_done_by_newest() -> None:
    """Pending is ordered by its meeting; sent by the newest request."""
    requests = [
        made(1, starts="2027-01-06T09:00:00+00:00"),
        made(2, starts="2027-01-05T09:00:00+00:00"),
        made(3, "approved", sent_at=NOW),
        made(4, "approved", sent_at=NOW, pseudonym="C-BBBB0002"),
    ]
    page = queue.page(requests, NOW, state="all")
    assert [r.id for _, r in page.entries] == [2, 1, 4, 3]


def test_a_typed_code_matches_any_part() -> None:
    """The typed part of a code finds it in any case; counts stay whole."""
    requests = [made(1), made(2, pseudonym="C-BBBB0002")]
    page = queue.page(requests, NOW, state="all", candidate="bbb")
    assert [r.id for _, r in page.entries] == [2]
    assert page.total == 1
    assert page.counts["pending"] == 2
    assert page.groups["pending"] == 1


def test_pages_follow_each_other_to_the_end() -> None:
    """Pages of a limit cover the list once, the last with no next."""
    requests = [made(n, "rejected", pseudonym=f"C-{n:08d}") for n in range(7)]
    seen, offset = [], 0
    while offset is not None:
        page = queue.page(requests, NOW, state="all", offset=offset, limit=3)
        seen += [r.id for _, r in page.entries]
        offset = page.next_offset
    assert seen == [6, 5, 4, 3, 2, 1, 0]


def test_a_chain_is_not_cut_between_pages() -> None:
    """A page goes on while the next request is of the same interview."""
    requests = [
        made(1, "rejected", pseudonym="C-11111111"),
        made(2, "approved", sent_at=NOW),
        made(3, "approved", sent_at=NOW, action="reschedule", parent=2),
        made(4, "approved", sent_at=NOW, action="reschedule", parent=2),
        made(5, "approved", sent_at=NOW, pseudonym="C-55555555"),
    ]
    page = queue.page(requests, NOW, state="all", limit=2)
    assert [r.id for _, r in page.entries] == [5, 4, 3, 2]
    assert page.next_offset == 4


def test_a_page_carries_the_whole_chain() -> None:
    """The requests of an interview on a page come along off the page."""
    requests = [made(1, "approved", sent_at=NOW), made(2, parent=1)]
    page = queue.page(requests, NOW, state="pending")
    assert [r.id for _, r in page.entries] == [2]
    assert [r.id for r in page.related] == [1, 2]


def test_old_cancels_are_left_out_after_30_days() -> None:
    """Cancelled 31 days ago is left out and counted; 29 days is listed."""
    requests = cancelled(1, 31) + cancelled(10, 29)
    page = queue.page(requests, NOW, state="all")
    assert sorted(r.id for _, r in page.entries) == [10, 11]
    assert page.hidden == 2
    assert page.counts["sent"] == 2


def test_a_cancel_of_exactly_30_days_stays() -> None:
    """The 30 days are counted inclusive, as the interface did."""
    page = queue.page(cancelled(1, 30), NOW, state="all")
    assert page.hidden == 0
    assert len(page.entries) == 2


def test_old_cancels_are_listed_on_request() -> None:
    """With old cancels asked for, they are listed and counted."""
    requests = cancelled(1, 31) + cancelled(10, 29)
    page = queue.page(requests, NOW, state="all", old_cancels=True)
    assert len(page.entries) == 4
    assert page.counts["sent"] == 4
    assert page.hidden == 2


def test_a_cancel_that_waits_hides_nothing() -> None:
    """Only a sent cancellation starts the 30 days."""
    requests = [
        made(1, "approved", sent_at=NOW - 60 * DAY),
        made(2, action="cancel", parent=1),
    ]
    assert queue.page(requests, NOW, state="all").hidden == 0


def test_a_linked_request_comes_off_the_page() -> None:
    """A request asked for by number comes back with its chain."""
    requests = cancelled(1, 40) + [made(5)]
    page = queue.page(requests, NOW, request_id=2)
    assert page.linked is not None and page.linked.id == 2
    assert {r.id for r in page.related} == {1, 2, 5}


def test_a_linked_request_on_the_page_is_not_doubled() -> None:
    """When the page holds the request, linked stays empty."""
    page = queue.page([made(1)], NOW, request_id=1)
    assert page.linked is None


def put(env: Env, pseudonym: str, status: str, sent: float | None) -> int:
    """Write a request into the API's log with a status; return its id."""
    log = env.app.state.services.approvals.log
    added = log.add(
        pseudonym,
        "invitation",
        "Recruiter",
        "first interview",
        "2027-01-04T09:00:00+00:00",
        45,
        "Room 4",
        "en",
    )
    with log.store.lock:
        log.store.connection.execute(
            "UPDATE approval SET status = ?, completed_at = ? WHERE id = ?",
            (status, sent, added.id),
        )
        log.store.connection.commit()
    return added.id


@pytest.fixture
def env(tmp_path: Path):
    built = Env(tmp_path)
    with built.client:
        yield built
    built.store.close()


def test_the_page_route_needs_the_token(env: Env) -> None:
    """Without the API token the list is not given."""
    assert env.client.get("/approvals/page").status_code == 401


def test_the_page_route_gives_a_page(env: Env) -> None:
    """The route filters, counts and pages on the server."""
    for n in range(5):
        put(env, f"C-{n:08d}", "rejected", None)
    put(env, "C-AAAAAAAA", "pending", None)
    reply = env.client.get(
        "/approvals/page",
        params={"state": "rejected", "limit": 2},
        headers=AUTH,
    )
    assert reply.status_code == 200
    body = reply.json()
    assert body["state"] == "rejected"
    assert len(body["items"]) == 2
    assert body["total"] == 5
    assert body["next_offset"] == 2
    assert body["counts"] == {
        "pending": 1,
        "approved": 0,
        "sent": 0,
        "rejected": 5,
        "edited": 0,
    }
    assert body["hidden_days"] == queue.KEEP_CANCELLED_DAYS


def test_the_page_route_hides_old_cancels(env: Env) -> None:
    """The server's clock decides which cancellations are old."""
    old = time.time() - 31 * DAY
    first = put(env, "C-AAAAAAAA", "approved", old - DAY)
    log = env.app.state.services.approvals.log
    cancel = log.add(
        "C-AAAAAAAA",
        "cancel",
        "Recruiter",
        "",
        "2027-01-04T09:00:00+00:00",
        45,
        "",
        "en",
        parent_id=first,
    )
    with log.store.lock:
        log.store.connection.execute(
            "UPDATE approval SET status = 'approved', completed_at = ? "
            "WHERE id = ?",
            (old, cancel.id),
        )
        log.store.connection.commit()
    body = env.client.get(
        "/approvals/page",
        params={"state": "all", "request": first},
        headers=AUTH,
    ).json()
    assert body["items"] == []
    assert body["hidden"] == 2
    assert body["linked"]["id"] == first
    shown = env.client.get(
        "/approvals/page",
        params={"state": "all", "old_cancels": True},
        headers=AUTH,
    ).json()
    assert len(shown["items"]) == 2


@pytest.mark.parametrize(
    "params",
    [{"state": "done"}, {"limit": 0}, {"limit": 301}, {"offset": -1}],
)
def test_the_page_route_refuses_bad_values(env: Env, params: dict) -> None:
    """An unknown filter or a limit out of bounds is 422."""
    reply = env.client.get("/approvals/page", params=params, headers=AUTH)
    assert reply.status_code == 422
