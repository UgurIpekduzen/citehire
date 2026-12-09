import os
import re
from pathlib import Path

import pytest

import config
from src import private_file
from src.identity import make_key
from tests.permissions import open_to_others

NAME = config.IDENTITY_KEY_VARIABLE
OTHER = "# settings\nDATA_MODE=real\nEVAL_OPENAI_API_KEY=sk-test\n"


def read_key(path: Path) -> str:
    """Read the key the way a dotenv reader does (the last line counts)."""
    found = make_key.effective_line(path.read_text().splitlines())
    assert found is not None
    return found[1]


def test_a_missing_file_is_created_for_the_owner_only(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    outcome = make_key.ensure_key(path)
    assert (outcome.action, outcome.length) == ("created", 64)
    assert re.fullmatch(r"[0-9a-f]{64}", read_key(path))
    assert not private_file.exposed(path)


def test_a_missing_line_is_added_and_the_rest_is_kept(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text(OTHER)
    assert make_key.ensure_key(path).action == "added"
    text = path.read_text()
    assert text.startswith(OTHER)
    assert len(read_key(path)) == 64


def test_a_file_without_a_final_newline_is_handled(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("DATA_MODE=real")
    make_key.ensure_key(path)
    lines = path.read_text().splitlines()
    assert lines[0] == "DATA_MODE=real" and lines[1].startswith(NAME)


@pytest.mark.parametrize(
    "empty", [f"{NAME}=", f'{NAME}=""', f"{NAME} = ", f"export {NAME}=''"]
)
def test_an_empty_line_is_filled_in_place(tmp_path: Path, empty: str) -> None:
    path = tmp_path / ".env"
    path.write_text(f"A=1\n{empty}\nB=2\n")
    assert make_key.ensure_key(path).action == "filled"
    lines = path.read_text().splitlines()
    assert lines[0] == "A=1" and lines[2] == "B=2"
    assert lines[1].startswith(f"{NAME}=") and len(read_key(path)) == 64


def test_a_commented_line_does_not_count(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text(f"# {NAME}=abc\n")
    assert make_key.ensure_key(path).action == "added"
    assert path.read_text().startswith(f"# {NAME}=abc\n")


def test_an_existing_key_is_never_touched(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    existing = "k" * 40
    path.write_bytes(f"{OTHER}{NAME}={existing}\n".encode())
    before = path.read_bytes()
    mtime = path.stat().st_mtime_ns
    outcome = make_key.ensure_key(path)
    assert (outcome.action, outcome.length, outcome.too_short) == (
        "kept",
        40,
        False,
    )
    assert path.read_bytes() == before
    assert path.stat().st_mtime_ns == mtime


def test_a_short_key_is_reported_and_still_not_replaced(
    tmp_path: Path,
) -> None:
    path = tmp_path / ".env"
    path.write_text(f"{NAME}=short\n")
    outcome = make_key.ensure_key(path)
    assert outcome.too_short and outcome.length == 5
    assert path.read_text() == f"{NAME}=short\n"
    assert make_key.main(["--env", str(path)]) == 1


def test_the_last_of_repeated_lines_is_the_one_that_counts(
    tmp_path: Path,
) -> None:
    path = tmp_path / ".env"
    path.write_text(f"{NAME}={'a' * 40}\n{NAME}=\n")
    assert make_key.ensure_key(path).action == "filled"
    assert path.read_text().splitlines()[0] == f"{NAME}={'a' * 40}"
    assert len(read_key(path)) == 64


def test_a_key_in_quotes_or_with_a_comment_is_read_without_them() -> None:
    assert make_key.value_of(' "abc def" ') == "abc def"
    assert make_key.value_of("abc  # note") == "abc"
    assert make_key.value_of("") == ""


def test_a_readable_file_is_closed_when_the_key_is_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / ".env"
    path.write_text("A=1\n")
    open_to_others(path)
    outcome = make_key.ensure_key(path)
    assert outcome.tightened
    assert not private_file.exposed(path)
    assert "now readable by you only" in make_key.describe(outcome, path)


def test_owner_permissions_are_not_widened_or_changed(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("A=1\n")
    private_file.restrict(path)
    os.chmod(path, 0o400)
    outcome = make_key.ensure_key(path)
    assert not outcome.tightened
    assert not os.access(path, os.W_OK)


def test_an_existing_key_does_not_change_the_permissions(
    tmp_path: Path,
) -> None:
    path = tmp_path / ".env"
    path.write_text(f"{NAME}={'k' * 40}\n")
    open_to_others(path)
    outcome = make_key.ensure_key(path)
    assert not outcome.tightened and outcome.exposed
    assert private_file.exposed(path)
    command = make_key.closing_command(path.name)
    assert command in make_key.describe(outcome, path)


def test_a_second_run_keeps_the_first_key(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    make_key.ensure_key(path)
    first = read_key(path)
    assert make_key.ensure_key(path).action == "kept"
    assert read_key(path) == first


def test_two_files_get_different_keys(tmp_path: Path) -> None:
    keys = set()
    for name in ("a", "b", "c"):
        path = tmp_path / name
        make_key.ensure_key(path)
        keys.add(read_key(path))
    assert len(keys) == 3


def test_the_key_is_accepted_by_the_config_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / ".env"
    make_key.ensure_key(path)
    monkeypatch.setenv(NAME, read_key(path))
    assert config.identity_db_key() == read_key(path)


def test_the_output_never_holds_the_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / ".env"
    for _ in range(2):
        assert make_key.main(["--env", str(path)]) == 0
    key = read_key(path)
    shown = capsys.readouterr()
    assert key not in shown.out + shown.err
    assert "length 64" in shown.out
    assert "already set" in shown.out


def test_no_leftover_temporary_file_stays(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("A=1\n")
    make_key.ensure_key(path)
    assert [p.name for p in tmp_path.iterdir()] == [".env"]


def test_the_api_token_is_made_the_same_way_in_its_own_variable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / ".env"
    path.write_text(f"{NAME}={'k' * 40}\n")
    assert make_key.main(["--env", str(path), "--name", "API_TOKEN"]) == 0
    lines = path.read_text().splitlines()
    assert lines[0] == f"{NAME}={'k' * 40}"
    token = make_key.effective_line(lines, "API_TOKEN")[1]
    assert len(token) == 64 and token != "k" * 40
    out = capsys.readouterr().out
    assert token not in out and "API_TOKEN added" in out
    assert "lost key" not in out  # a token can be made again
    make_key.main(["--env", str(path), "--name", "API_TOKEN"])
    assert (
        make_key.effective_line(path.read_text().splitlines(), "API_TOKEN")[1]
        == token
    )


def test_a_token_in_the_env_is_accepted_by_the_config_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / ".env"
    make_key.ensure_key(path, "API_TOKEN", config.API_TOKEN_MIN_LENGTH)
    token = make_key.effective_line(
        path.read_text().splitlines(), "API_TOKEN"
    )[1]
    monkeypatch.setenv("API_TOKEN", token)
    assert config.api_token() == token
    monkeypatch.setenv("API_TOKEN", "short")
    with pytest.raises(config.ConfigError):
        config.api_token()
    monkeypatch.delenv("API_TOKEN")
    assert config.api_token() is None


def jitsi_values(path: Path) -> dict[str, str]:
    found = {}
    for name in config.JITSI_SECRET_VARIABLES:
        line = make_key.effective_line(path.read_text().splitlines(), name)
        assert line is not None, name
        found[name] = line[1]
    return found


def test_the_jitsi_secrets_are_made_and_never_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / ".env.jitsi"
    code = make_key.main(["--jitsi", "--env-jitsi", str(path)])
    shown = capsys.readouterr().out
    values = jitsi_values(path)
    assert code == 0 and not private_file.exposed(path)
    assert len(set(values.values())) == 3
    for name, value in values.items():
        assert re.fullmatch(r"[0-9a-f]{64}", value), name
        assert value not in shown and name in shown


def test_a_set_jitsi_secret_is_kept_and_the_rest_are_added(
    tmp_path: Path,
) -> None:
    path = tmp_path / ".env.jitsi"
    path.write_text("JWT_APP_SECRET=" + "a" * 40 + "\n")
    assert make_key.main(["--jitsi", "--env-jitsi", str(path)]) == 0
    values = jitsi_values(path)
    assert values["JWT_APP_SECRET"] == "a" * 40
    assert len(values["JVB_AUTH_PASSWORD"]) == 64
    before = path.read_text()
    assert make_key.main(["--jitsi", "--env-jitsi", str(path)]) == 0
    assert path.read_text() == before


def test_a_short_jitsi_secret_is_reported_and_not_replaced(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / ".env.jitsi"
    path.write_text("JVB_AUTH_PASSWORD=short\n")
    assert make_key.main(["--jitsi", "--env-jitsi", str(path)]) == 1
    assert "shorter than the 32" in capsys.readouterr().out
    assert jitsi_values(path)["JVB_AUTH_PASSWORD"] == "short"
