"""Tests of the cloud reading of postings, with no network."""

import json
import stat
from pathlib import Path

import pytest

import config
from src import cloud_reading
from tests.test_api import POSTING, fake_extraction
from tests.test_api_m2 import AUTH, Env

KEY = "sk-" + "k" * 40
TEXT = "We need Python."


class Provider:
    """A stand-in for the provider: keeps what it was sent."""

    def __init__(self, reply: str | Exception | None = None) -> None:
        """Answer with one requirement unless told otherwise."""
        item = {
            "skill": "Python",
            "importance": "required",
            "min_years": None,
            "quote": "Python",
        }
        self.reply = reply or json.dumps(
            {"title": "Developer", "requirements": [item]}
        )
        self.sent: list[str] = []
        self.keys: list[str] = []

    def make(self, model: str, key: str) -> "Provider":
        """Stand for the client's constructor."""
        self.keys.append(key)
        return self

    def __call__(self, prompt: str) -> str:
        """Answer or fail as told."""
        self.sent.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def reading(
    tmp_path: Path, provider: Provider, on: bool = True
) -> cloud_reading.CloudReading:
    """Make a reading whose settings live in the test's folder."""
    made = cloud_reading.CloudReading(
        cloud_reading.Settings(tmp_path / "cloud.json"), provider.make
    )
    if on:
        made.update(True, KEY)
    return made


@pytest.fixture
def real_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """The strict data mode, with the kill switch off."""
    monkeypatch.setenv("DATA_MODE", "real")
    monkeypatch.delenv(config.CLOUD_PAUSED_VARIABLE, raising=False)


def test_it_is_off_until_turned_on(tmp_path: Path, real_mode: None) -> None:
    """A new installation sends nothing."""
    provider = Provider()
    made = reading(tmp_path, provider, on=False)
    got = made.extract(TEXT, fake_extraction)
    assert (got.read_by, got.skipped) == ("local", None)
    assert provider.sent == [] and not made.state()["enabled"]


def test_when_on_the_cloud_reads_in_real_mode(
    tmp_path: Path, real_mode: None
) -> None:
    """The person's setting is what lets a posting out."""
    provider = Provider()
    got = reading(tmp_path, provider).extract(TEXT, fake_extraction)
    assert got.read_by == "cloud"
    assert [r.skill for r in got.extraction.requirements] == ["Python"]
    assert provider.keys == [KEY] and TEXT in provider.sent[0]


@pytest.mark.parametrize(
    ("reply", "why"),
    [
        (cloud_reading.CloudError("503"), cloud_reading.UNREACHABLE),
        ("not json", cloud_reading.ANSWER),
    ],
)
def test_a_failing_provider_leaves_it_to_the_local(
    tmp_path: Path, real_mode: None, reply: object, why: str
) -> None:
    """No answer or an unusable one: the local model reads."""
    made = reading(tmp_path, Provider(reply))
    got = made.extract(TEXT, fake_extraction)
    assert (got.read_by, got.skipped) == ("local", why)


def test_a_named_person_keeps_a_posting_home(
    tmp_path: Path, real_mode: None
) -> None:
    """The gate stops it before the provider is asked."""
    provider = Provider()
    made = reading(tmp_path, provider)
    got = made.extract(TEXT + "\nContact: Mira Quill", fake_extraction)
    assert (got.read_by, got.skipped) == ("local", cloud_reading.IDENTITY)
    assert provider.sent == []


def test_the_kill_switch_stops_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The switch that closes the cloud closes this too."""
    monkeypatch.setenv(config.CLOUD_PAUSED_VARIABLE, "1")
    provider = Provider()
    got = reading(tmp_path, provider).extract(TEXT, fake_extraction)
    assert got.skipped == cloud_reading.PAUSED and provider.sent == []


def test_the_key_file_is_for_its_owner(tmp_path: Path) -> None:
    """The kept key cannot be read by other users."""
    made = reading(tmp_path, Provider())
    mode = stat.S_IMODE((tmp_path / "cloud.json").stat().st_mode)
    assert mode == 0o600
    assert KEY not in json.dumps(made.state())


def test_forgetting_the_key_turns_it_off(tmp_path: Path) -> None:
    """With no key there is nothing to be on."""
    made = reading(tmp_path, Provider())
    made.forget_key()
    assert made.state() == {
        "enabled": False,
        "has_key": False,
        "model": config.CLOUD_READING_MODEL,
        "paused": config.cloud_paused(),
    }
    with pytest.raises(ValueError):
        made.update(True, None)


def test_the_client_hides_the_key_in_errors() -> None:
    """A refusal of the server is told by its number only."""
    client = cloud_reading.OpenAIClient("m", KEY, http=Refusing())
    with pytest.raises(cloud_reading.CloudError) as caught:
        client("text")
    assert str(caught.value) == "the server answered 401"


class Refusing:
    """A stand-in HTTP client whose server refuses the key."""

    status_code = 401

    def post(self, url: str, **kwargs: object) -> "Refusing":
        """Answer with the refusal."""
        return self


def test_the_api_sets_it_and_never_returns_the_key(
    tmp_path: Path, real_mode: None
) -> None:
    """A change needs the token, and an upload says who read it."""
    provider = Provider()
    env = Env(tmp_path, cloud=reading(tmp_path, provider, on=False))
    with env.client as api:
        assert api.get("/cloud-reading").json()["enabled"] is False
        assert api.put("/cloud-reading", json={}).status_code == 401
        assert api.delete("/cloud-reading/key").status_code == 401
        off = api.put("/cloud-reading", json={"enabled": True}, headers=AUTH)
        assert off.status_code == 409
        on = api.put(
            "/cloud-reading",
            json={"enabled": True, "key": KEY},
            headers=AUTH,
        )
        assert on.json()["enabled"] and KEY not in on.text
        # It spends the person's key: no token, no reading.
        refused = api.post("/postings", json={"text": POSTING})
        assert refused.status_code == 401 and not provider.sent
        made = api.post(
            "/postings", json={"text": POSTING}, headers=AUTH
        ).json()
        assert made["read_by"] == "cloud" and provider.sent
        gone = api.delete("/cloud-reading/key", headers=AUTH).json()
        assert gone["has_key"] is False
    env.store.close()


def test_an_app_made_for_tests_has_no_cloud(tmp_path: Path) -> None:
    """Only the real app is given the reading."""
    env = Env(tmp_path)
    with env.client as api:
        assert api.get("/cloud-reading", headers=AUTH).status_code == 404
        made = api.post("/postings", json={"text": POSTING}).json()
        assert made["read_by"] == "local"
    env.store.close()


def test_a_personal_trait_is_not_a_requirement(
    tmp_path: Path, real_mode: None
) -> None:
    """A cloud answer's soft skills are dropped, a skill with them kept."""
    names = ["teamwork", "production planning", "Planlama"]
    items = [
        {"skill": n, "importance": "required", "min_years": None, "quote": n}
        for n in names
    ]
    provider = Provider(json.dumps({"title": None, "requirements": items}))
    got = reading(tmp_path, provider).extract(
        ", ".join(names), fake_extraction
    )
    kept = [r.skill for r in got.extraction.requirements]
    assert kept == ["production planning"]
    dropped = [d.skill for d in got.extraction.dropped]
    assert dropped == ["teamwork", "Planlama"]
