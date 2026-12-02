"""The bulk import of CV files through the API."""

from functools import partial
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from eval import identity_cases
from src import cv_import
from src.api.app import create_app
from src.api.repository import Repository
from src.identity import intake
from src.knowledge import ocr
from tests.test_api import KEY, LOOPBACK, QuotingJudge, fake_extraction
from tests.test_api_pdf import APART, Page, Skipping, nothing
from tests.test_ocr import pdf_of

CASE = identity_cases.make_case("classic", identity_cases.SEED)


class Env:
    """The real app over stand-in models, and a client for it."""

    def __init__(self, tmp_path: Path, text: str) -> None:
        self.store = intake.Store(tmp_path / "id.db", KEY)
        self.page = Page(text)
        app = create_app(
            self.store,
            extractor=fake_extraction,
            judge=QuotingJudge(),
            repository=Repository(),
            read_files=partial(
                ocr.read_many, read_page=self.page, unload=nothing
            ),
        )
        self.client = TestClient(app, base_url=LOOPBACK)

    def close(self) -> None:
        self.client.close()
        self.store.close()


@pytest.fixture
def env(tmp_path: Path):
    """An app whose reading model returns a made-up CV."""
    built = Env(tmp_path, CASE.text)
    yield built
    built.close()


def folder_of(tmp_path: Path, names: list[str]) -> list[Path]:
    """Write one-page PDFs (and other files) and return the paths in order."""
    root = tmp_path / "cvs"
    root.mkdir()
    for name in names:
        (root / name).write_bytes(
            pdf_of(1) if name.endswith(".pdf") else b"text"
        )
    return cv_import.find_files(root, False)[0]


def test_files_are_found_in_name_order_and_others_counted(tmp_path) -> None:
    root = tmp_path / "cvs"
    root.mkdir()
    for name in ("b.pdf", "a.PNG", "c.txt", "d.csv", "e.jpeg"):
        (root / name).write_bytes(b"x")
    files, skipped = cv_import.find_files(root, False)
    assert [f.name for f in files] == ["a.PNG", "b.pdf", "e.jpeg"]
    assert skipped == 2


def test_a_folder_is_read_without_its_subfolders_by_default(tmp_path) -> None:
    root = tmp_path / "cvs"
    (root / "more").mkdir(parents=True)
    (root / "a.pdf").write_bytes(b"x")
    (root / "more" / "b.pdf").write_bytes(b"x")
    assert len(cv_import.find_files(root, False)[0]) == 1
    assert len(cv_import.find_files(root, True)[0]) == 2


def test_a_pdf_goes_in_and_the_same_file_is_unchanged(env, tmp_path) -> None:
    files = folder_of(tmp_path, ["one.pdf", "two.pdf"])
    lines: list[str] = []
    summary = cv_import.import_files(env.client, files, out=lines.append)
    # The two files read the same made-up CV: one person, added once.
    assert summary.counts == {"added": 1, "unchanged": 1}
    assert summary.failed == 0 and summary.pages == 2
    assert len(env.client.get("/cvs").json()) == 1
    # Each file: its page, and the top of it once more.
    assert env.page.calls == 4


def test_the_lines_hold_no_file_name_unless_asked(env, tmp_path) -> None:
    files = folder_of(tmp_path, ["Ada Lovelace.pdf"])
    quiet: list[str] = []
    cv_import.import_files(env.client, files, out=quiet.append)
    assert "Ada" not in "".join(quiet) and "added C-" in quiet[0]
    named: list[str] = []
    cv_import.import_files(
        env.client, files, show_names=True, out=named.append
    )
    assert "Ada Lovelace.pdf" in named[0]


def test_nothing_of_the_cv_is_printed(env, tmp_path) -> None:
    files = folder_of(tmp_path, ["one.pdf"])
    lines: list[str] = []
    cv_import.import_files(env.client, files, out=lines.append)
    printed = "\n".join(lines)
    for value in (CASE.name, CASE.email, *CASE.phones):
        assert value not in printed


def test_a_file_the_api_refuses_is_counted_and_the_rest_go_on(
    env, tmp_path
) -> None:
    root = tmp_path / "cvs"
    root.mkdir()
    (root / "a.pdf").write_bytes(b"not a pdf at all")
    (root / "b.pdf").write_bytes(pdf_of(1))
    files = cv_import.find_files(root, False)[0]
    summary = cv_import.import_files(env.client, files, out=lambda _: None)
    assert summary.counts == {"failed": 1, "added": 1}
    assert "not a PDF" in next(iter(summary.reasons))


def test_a_file_over_the_limit_is_not_sent(env, tmp_path, monkeypatch) -> None:
    files = folder_of(tmp_path, ["big.pdf"])
    monkeypatch.setattr(cv_import.config, "OCR_MAX_FILE_BYTES", 10)
    summary = cv_import.import_files(env.client, files, out=lambda _: None)
    assert summary.failed == 1 and env.page.calls == 0
    assert "not sent" in next(iter(summary.reasons))


def answering(code: int, detail: str = "no") -> httpx.Client:
    """A client whose server always answers with this code."""
    return httpx.Client(
        base_url="http://api",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(code, json={"detail": detail})
        ),
    )


def test_three_unavailable_answers_stop_the_run(tmp_path) -> None:
    files = folder_of(tmp_path, [f"{n}.pdf" for n in range(6)])
    summary = cv_import.import_files(
        answering(503, "the OCR model did not answer"),
        files,
        out=lambda _: None,
    )
    assert summary.failed == 3 and "not available" in summary.stopped


def test_a_full_pool_stops_the_run(tmp_path) -> None:
    files = folder_of(tmp_path, ["a.pdf", "b.pdf"])
    summary = cv_import.import_files(
        answering(409, "the pool holds at most 500 CVs"),
        files,
        out=lambda _: None,
    )
    assert summary.failed == 1 and summary.stopped == "the pool is full"


def refuse(request: httpx.Request) -> httpx.Response:
    """Fail the way a closed port does."""
    raise httpx.ConnectError("closed", request=request)


def test_an_unreachable_api_stops_the_run(tmp_path) -> None:
    files = folder_of(tmp_path, ["a.pdf", "b.pdf"])
    client = httpx.Client(
        base_url="http://api", transport=httpx.MockTransport(refuse)
    )
    summary = cv_import.import_files(client, files, out=lambda _: None)
    assert summary.failed == 1 and "cannot be reached" in summary.stopped


def test_the_report_names_counts_reasons_and_time(env, tmp_path) -> None:
    files = folder_of(tmp_path, ["one.pdf"])
    summary = cv_import.import_files(env.client, files, out=lambda _: None)
    summary.skipped = 2
    text = "\n".join(cv_import.report(summary, 1))
    assert "1 files found, 1 processed, 2 skipped" in text
    assert "added 1, updated 0, already in the pool 0, failed 0" in text
    assert "1 page(s)" in text


def test_the_exit_code_is_one_when_a_file_failed(
    tmp_path, monkeypatch
) -> None:
    root = tmp_path / "cvs"
    root.mkdir()
    (root / "a.pdf").write_bytes(b"x")
    transport = httpx.MockTransport(
        lambda request: httpx.Response(422, json={"detail": "broken"})
    )
    real = httpx.Client
    monkeypatch.setattr(
        cv_import.httpx,
        "Client",
        lambda **kwargs: real(transport=transport, **kwargs),
    )
    assert cv_import.main([str(root)]) == 1
    assert cv_import.main([str(root), "--dry-run"]) == 0
    assert cv_import.main([str(tmp_path / "missing")]) == 2


def test_a_file_read_in_part_is_said(env, tmp_path) -> None:
    files = folder_of(tmp_path, ["one.pdf"])
    env.page.__class__ = Skipping
    lines: list[str] = []
    cv_import.import_files(env.client, files, out=lines.append)
    assert "read only in part" in lines[0]


def test_dates_apart_are_said(env, tmp_path) -> None:
    files = folder_of(tmp_path, ["one.pdf"])
    env.page.text = CASE.text + APART
    lines: list[str] = []
    cv_import.import_files(env.client, files, out=lines.append)
    assert "dates apart from their jobs" in lines[0]
