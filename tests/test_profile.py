import re
import shutil
import typing
from pathlib import Path

import pytest
import yaml
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from pydantic import BaseModel

import config
from src.api import app as api
from src.api import schemas
from src.guardrails import profile
from src.guardrails.profile import FieldNotAllowedError, ProfileError
from src.guardrails.protected import protected_categories
from src.identity import intake
from tests.test_api import (
    GIVEN,
    KEY,
    LOOPBACK,
    POSTING,
    ScriptedJudge,
    fake_extraction,
)

PROFILES = Path(profile.PROFILES_DIR)

VALID = {
    "name": "trial",
    "title": "Trial",
    "protected_categories": ["gender"],
    "fields": {"output": ["pseudonym", "score"], "outside": ["content"]},
}


def write(directory: Path, stem: str, **changes: object) -> None:
    """Write a profile file made from VALID with some changes."""
    data = {**VALID, **changes}
    (directory / f"{stem}.yaml").write_text(yaml.safe_dump(data))


def test_the_shipped_profiles_load_and_differ() -> None:
    assert profile.available() == ["gdpr", "kvkk"]
    kvkk, gdpr = profile.load("kvkk"), profile.load("gdpr")
    assert "military_service" in kvkk.categories
    assert "military_service" not in gdpr.categories
    text = "Completed military service is required."
    assert protected_categories(text, kvkk) == ["military_service"]
    assert protected_categories(text, gdpr) == []
    # What both treat alike.
    assert protected_categories("Male candidates only", gdpr) == ["gender"]
    assert protected_categories("No disabilities", kvkk) == ["disability"]


def test_the_default_profile_is_kvkk(monkeypatch) -> None:
    monkeypatch.delenv(config.LEGAL_PROFILE_VARIABLE, raising=False)
    assert profile.active().name == "kvkk"
    monkeypatch.setenv(config.LEGAL_PROFILE_VARIABLE, " GDPR ")
    assert profile.active().name == "gdpr"
    assert protected_categories("Completed military service") == []


def test_an_unknown_profile_is_refused_with_the_available_names(
    monkeypatch,
) -> None:
    monkeypatch.setenv(config.LEGAL_PROFILE_VARIABLE, "nowhere")
    with pytest.raises(ProfileError, match="available: gdpr, kvkk"):
        profile.active()
    with pytest.raises(ProfileError, match="not a profile name"):
        profile.load("../kvkk")


def test_the_catalog_patterns_all_compile_and_are_all_used() -> None:
    catalog = profile.catalog()
    used = set()
    for name in profile.available():
        used |= set(profile.load(name).categories)
    assert used <= set(catalog)
    # A category nobody uses is dead weight in the catalog.
    assert set(catalog) <= used


def test_a_profile_changes_what_may_be_carried(tmp_path: Path) -> None:
    write(tmp_path, "narrow", name="narrow")
    write(
        tmp_path,
        "wide",
        name="wide",
        fields={
            "output": ["pseudonym", "score", "rank"],
            "outside": ["content", "question"],
        },
    )
    narrow = profile.load("narrow", tmp_path)
    wide = profile.load("wide", tmp_path)
    reply = {"candidates": [{"pseudonym": "C-1", "score": 1, "rank": 1}]}
    with pytest.raises(FieldNotAllowedError) as narrow_error:
        narrow.screen("output", reply)
    assert narrow_error.value.names == ["candidates", "rank"]
    with pytest.raises(FieldNotAllowedError) as wide_error:
        wide.screen("output", reply)
    assert wide_error.value.names == ["candidates"]
    wide.screen("output", {"pseudonym": "C-1", "score": 1, "rank": 1})
    wide.screen("outside", {"content": "x", "question": "y"})
    with pytest.raises(FieldNotAllowedError):
        narrow.screen("outside", {"content": "x", "question": "y"})


def test_screening_names_the_keys_and_never_the_values() -> None:
    kvkk = profile.load("kvkk")
    secret = "ayse.ornek@example.com"
    with pytest.raises(FieldNotAllowedError) as error:
        kvkk.screen("output", [{"pseudonym": "C-1", "email": secret}])
    assert error.value.names == ["email"]
    assert secret not in str(error.value)
    with pytest.raises(ValueError, match="unknown destination"):
        kvkk.allowed("inside")


@pytest.mark.parametrize(
    "field",
    ["name", "email", "phones", "links", "photo", "birth_date", "gender"],
)
@pytest.mark.parametrize("destination", ["output", "outside"])
def test_a_profile_can_not_allow_an_identity_field(
    tmp_path: Path, field: str, destination: str
) -> None:
    fields = {"output": ["pseudonym"], "outside": ["content"]}
    fields[destination] = [*fields[destination], field]
    write(tmp_path, "trial", fields=fields)
    with pytest.raises(ProfileError, match="can not be allowed"):
        profile.load("trial", tmp_path)


@pytest.mark.parametrize(
    "changes",
    [
        {"protected_categories": []},
        {"protected_categories": ["no_such_category"]},
        {"protected_categories": ["gender", "gender"]},
        {"name": "other"},
        {"name": "Bad Name"},
        {"unexpected": 1},
        {"fields": {"output": ["Bad Field"], "outside": []}},
        {"fields": {"output": ["a", "a"], "outside": []}},
        {"fields": {"output": []}},
    ],
)
def test_a_broken_profile_does_not_load(tmp_path: Path, changes: dict) -> None:
    write(tmp_path, "trial", **changes)
    with pytest.raises(ProfileError):
        profile.load("trial", tmp_path)


def test_a_new_profile_is_one_file_and_no_code(tmp_path: Path) -> None:
    template = PROFILES / "_template.yaml"
    assert "_template" not in profile.available()
    text = template.read_text().replace("name: template", "name: uk")
    (tmp_path / "uk.yaml").write_text(text)
    assert profile.available(tmp_path) == ["uk"]
    uk = profile.load("uk", tmp_path)
    assert protected_categories("Male candidates only", uk) == ["gender"]
    # The template itself is a valid profile once it is renamed.
    shutil.copy(template, tmp_path / "template.yaml")
    assert profile.load("template", tmp_path).title.startswith("Template")


def test_the_postings_of_the_golden_set_are_unchanged_under_both() -> None:
    from eval import postings

    clean = [e for e in postings.load() if not e.protected]
    for name in profile.available():
        chosen = profile.load(name)
        assert all(protected_categories(e.text, chosen) == [] for e in clean)


def schema_keys(model: type[BaseModel], seen: set | None = None) -> set[str]:
    """Collect the field names of a reply model and of the models in it."""
    seen = seen if seen is not None else set()
    names: set[str] = set()
    for name, field in model.model_fields.items():
        names.add(name)
        for part in (field.annotation, *typing.get_args(field.annotation)):
            for inner in typing.get_args(part) or (part,):
                if (
                    isinstance(inner, type)
                    and issubclass(inner, BaseModel)
                    and inner not in seen
                ):
                    seen.add(inner)
                    names |= schema_keys(inner, seen)
    return names


def reply_model(route: APIRoute) -> type[BaseModel] | None:
    """Return the model of a route's reply (the item of a list)."""
    model = route.response_model
    args = typing.get_args(model)
    model = args[0] if args else model
    ok = isinstance(model, type) and issubclass(model, BaseModel)
    return model if ok else None


def routes_of_the_app() -> list[APIRoute]:
    return [r for r in api.router.routes if isinstance(r, APIRoute)]


def test_every_reply_about_candidates_is_screened() -> None:
    # The approval endpoints are exempt: they need the bearer token and
    # show the approver's own name by design.
    for route in routes_of_the_app():
        model = reply_model(route)
        if model is None or route.path.startswith("/approvals"):
            continue
        # A reply that names a pseudonym must be screened. The converse is
        # not required: the agent run lists pseudonyms as values (`order`).
        if "pseudonym" in schema_keys(model):
            assert api.CANDIDATE_DATA in route.tags, route.path


@pytest.mark.parametrize("name", ["kvkk", "gdpr"])
def test_the_profiles_allow_every_field_of_the_candidate_replies(
    name: str,
) -> None:
    allowed = profile.load(name).output
    for route in routes_of_the_app():
        if api.CANDIDATE_DATA not in route.tags:
            continue
        model = reply_model(route)
        assert model is not None
        assert schema_keys(model) <= allowed, (
            route.path,
            sorted(schema_keys(model) - allowed),
        )


def test_a_reply_with_a_refused_name_is_blocked(
    tmp_path: Path, monkeypatch
) -> None:
    # A profile that does not allow "coverage": the ranking must not leave.
    write(
        tmp_path,
        "strict",
        name="strict",
        fields={
            "output": ["posting_id", "candidates", "rank", "pseudonym"],
            "outside": ["content"],
        },
    )
    strict = profile.load("strict", tmp_path)
    monkeypatch.setattr(profile, "active", lambda: strict)
    store = intake.Store(tmp_path / "id.db", KEY)
    judge = ScriptedJudge()
    app = api.create_app(store, extractor=fake_extraction, judge=judge)
    with TestClient(app, base_url=LOOPBACK) as client:
        posting = client.post("/postings", json={"text": POSTING}).json()
        client.post("/cvs", json={"text": "Python developer."}, headers=GIVEN)
        reply = client.get(f"/postings/{posting['posting_id']}/ranking")
        errors = client.get("/postings/P-NOPE/ranking")
    store.close()
    assert reply.status_code == 500
    assert "not allowed in output" in reply.json()["detail"]
    assert "coverage" in reply.json()["detail"]
    assert not re.search(r"C-[0-9A-F]{8}", reply.text)
    # An error body is not screened: it carries no candidate data.
    assert errors.status_code == 404


def test_the_app_does_not_start_with_an_unknown_profile(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv(config.LEGAL_PROFILE_VARIABLE, "nowhere")
    store = intake.Store(tmp_path / "id.db", KEY)
    try:
        with pytest.raises(ProfileError):
            api.create_app(store)
    finally:
        store.close()


def test_the_schemas_module_is_the_source_of_the_reply_models() -> None:
    assert schemas.CardOut in {reply_model(r) for r in routes_of_the_app()}
