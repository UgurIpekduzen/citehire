"""Tests of the counts kept about how uploaded postings are read."""

from pathlib import Path

from fastapi.testclient import TestClient

import config
from src import cloud_reading
from src.api import reading_signals
from src.api.app import create_app
from src.api.repository import Repository
from src.identity import intake
from src.knowledge import job_posting
from src.knowledge.job_posting import Requirement

LOOPBACK = "http://127.0.0.1:8000"
TOKEN = "t" * 32
KEY = "signals-test-passphrase-" + "k" * 20
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def item(skill: str, importance: str = "required", **more) -> Requirement:
    return Requirement(skill=skill, importance=importance, quote=skill, **more)


READ = [
    item("Python", min_years=3),
    item("Django", group="alt-1"),
    item("Flask", group="alt-1"),
    item("a very long name of five words", "preferred"),
]


def read(text: str) -> job_posting.Extraction:
    return job_posting.Extraction(
        title="Developer",
        requirements=list(READ),
        excluded=(),
        dropped=(job_posting.Dropped("team player", "a personal trait"),),
        prompt_tokens=0,
        output_tokens=0,
        seconds=0.0,
    )


def client(tmp_path: Path, repository: Repository) -> TestClient:
    store = intake.Store(tmp_path / "identity.db", KEY)
    app = create_app(store, extractor=read, repository=repository, token=TOKEN)
    return TestClient(app, base_url=LOOPBACK)


def confirm(api: TestClient, posting_id: str, items: list) -> None:
    body = {
        "requirements": [
            i.model_dump(include=set(type(i).model_fields)) for i in items
        ]
    }
    path = f"/postings/{posting_id}/requirements"
    assert api.put(path, json=body).status_code == 200


def test_a_reading_is_counted() -> None:
    """Items, drops, long names, preferred and groups, one each way."""
    assert reading_signals.of_reading(read("")) == {
        "items": 4,
        "dropped": 1,
        "excluded": 0,
        "long_names": 1,
        "preferred": 1,
        "groups": 1,
    }


def test_the_corrections_are_counted() -> None:
    """A removal, an addition, a weight, years and an ungrouping."""
    after = [
        item("python", "preferred", min_years=5),
        item("Django"),
        item("Flask", group="alt-1"),
        item("SQL"),
    ]
    assert reading_signals.corrections(READ, after) == {
        "removed": 1,
        "added": 1,
        "importance_changed": 1,
        "years_changed": 1,
        "ungrouped": 1,
    }


def test_a_removed_alternative_counts_once() -> None:
    """The one left over lost its group because of the removal."""
    after = [READ[0], item("Django"), READ[3]]
    found = reading_signals.corrections(READ, after)
    assert (found["removed"], found["ungrouped"]) == (1, 0)


def test_only_the_first_confirmation_counts(tmp_path: Path) -> None:
    """A later edit compares the person's list with their own."""
    repository = Repository()
    with client(tmp_path, repository) as api:
        posting = api.post("/postings", json={"text": "Python"}).json()
        confirm(api, posting["posting_id"], READ[:3])
        confirm(api, posting["posting_id"], READ[:1])
        found = api.get("/reading-signals", headers=AUTH).json()
    [local] = found["readers"]
    assert local["read_by"] == "local"
    assert (local["reviewed"], local["removed"]) == (1, 1)
    assert local["untouched"] == 0


def test_no_text_is_kept(tmp_path: Path) -> None:
    """The table holds an id, the reader, the reason and numbers."""
    repository = Repository()
    with client(tmp_path, repository) as api:
        api.post("/postings", json={"text": "a secret posting"})
    [row] = repository.connection.execute(
        "SELECT * FROM reading_signal"
    ).fetchall()
    assert [v for v in row if isinstance(v, str)] == [row[0], "local", ""]


def test_a_skipped_cloud_is_counted(tmp_path: Path, monkeypatch) -> None:
    """The reason a posting meant for the cloud stayed here is summed."""
    cloud = cloud_reading.CloudReading(
        cloud_reading.Settings(tmp_path / "cloud.json")
    )
    cloud.update(True, "key")
    monkeypatch.setattr(config, "cloud_paused", lambda: True)
    store = intake.Store(tmp_path / "identity.db", KEY)
    app = create_app(store, extractor=read, token=TOKEN, cloud=cloud)
    with TestClient(app, base_url=LOOPBACK) as api:
        api.post("/postings", json={"text": "Python"})
        found = api.get("/reading-signals", headers=AUTH).json()
    assert found["skipped"] == {"paused": 1}


def test_only_the_latest_are_summed(tmp_path: Path, monkeypatch) -> None:
    """An old posting leaves the window."""
    monkeypatch.setattr(config, "SIGNAL_WINDOW", 2)
    with client(tmp_path, Repository()) as api:
        for _ in range(3):
            api.post("/postings", json={"text": "Python"})
        found = api.get("/reading-signals", headers=AUTH).json()
    assert found["postings"] == 2


def test_the_counts_need_the_token(tmp_path: Path) -> None:
    with client(tmp_path, Repository()) as api:
        assert api.get("/reading-signals").status_code == 401
