"""Adding a posting of your own to the demo through the API."""

from pathlib import Path

import pytest

from eval import demo


class FakeClient:
    """A stand-in for the demo's API client: it answers the three calls."""

    def __init__(self, requirements=None, approved=False) -> None:
        self.requirements = (
            [
                {
                    "skill": "Python",
                    "importance": "required",
                    "min_years": 3,
                    "quote": "3 years of Python",
                },
                {
                    "skill": "Docker",
                    "importance": "preferred",
                    "min_years": None,
                    "quote": "Docker is a plus",
                },
            ]
            if requirements is None
            else requirements
        )
        self.approved = approved
        self.calls: list[tuple[str, str]] = []
        self.confirmed: list[dict] = []

    def posting(self) -> dict:
        """The posting as the API describes it."""
        return {
            "posting_id": "P-1",
            "title": "Backend Developer",
            "requirements": self.requirements,
            "excluded": [],
            "dropped": [],
            "approved": self.approved,
        }

    def ok(self, method: str, path: str, **kwargs) -> dict:
        """Answer a call that must succeed."""
        self.calls.append((method, path))
        if method == "PUT":
            self.confirmed = kwargs["json"]["requirements"]
            self.approved = True
        return self.posting()


def test_the_lines_name_the_requirements_and_the_state() -> None:
    lines = demo.posting_lines(FakeClient().posting())
    assert lines[0] == "P-1: Backend Developer"
    assert any(
        "required" in line and "Python, 3+ years" in line for line in lines
    )
    assert any("preferred" in line and "Docker" in line for line in lines)
    assert lines[-1].strip() == "draft (not approved)"


def test_a_posting_stays_a_draft_unless_it_is_approved() -> None:
    client = FakeClient()
    posting = demo.post_posting(client, "text", approve=False)
    assert posting["approved"] is False
    assert [c[0] for c in client.calls] == ["POST"]


def test_approving_confirms_the_requirements_as_read() -> None:
    client = FakeClient()
    posting = demo.post_posting(client, "text", approve=True)
    assert posting["approved"] is True
    assert [c[0] for c in client.calls] == ["POST", "GET", "PUT"]
    assert [r["skill"] for r in client.confirmed] == ["Python", "Docker"]
    assert client.confirmed[0] == {
        "skill": "Python",
        "importance": "required",
        "min_years": 3,
        "quote": "3 years of Python",
    }


def test_a_posting_without_requirements_is_not_approved() -> None:
    with pytest.raises(SystemExit):
        demo.approve_posting(FakeClient(requirements=[]), "P-1")


def test_the_command_prints_the_list_and_how_to_publish(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    monkeypatch.setenv("DATA_MODE", "demo")
    monkeypatch.setattr(demo, "Client", FakeClient)
    posting = tmp_path / "posting.txt"
    posting.write_text("Backend Developer\nRequired: Python", "utf-8")
    assert demo.main(["post", str(posting)]) == 0
    out = capsys.readouterr().out
    assert (
        "P-1: Backend Developer" in out and "task demo-approve -- P-1" in out
    )
    assert "Required: Python" not in out


def test_the_command_refuses_outside_the_demo_mode(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DATA_MODE", "real")
    with pytest.raises(SystemExit):
        demo.main(["post", str(tmp_path / "x.txt")])


def test_a_missing_file_or_id_is_said_in_words(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DATA_MODE", "demo")
    monkeypatch.setattr(demo, "Client", FakeClient)
    for argv in (["post"], ["approve"], ["post", str(tmp_path / "no.txt")]):
        with pytest.raises(SystemExit):
            demo.main(argv)
