import ast
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from eval import identity_cases
from src.approval.service import ApprovalError, ApprovalService
from src.identity import detect
from src.identity.store import IdentityStore, IdentityStoreError

KEY = "approval-passphrase-" + "z" * 24
NOW = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)
# The same Monday 10:00 as three days after NOW, two years later: the
# approval service checks the real clock when it carries an action out, so a
# start close to NOW is in the past some day and the tests fail with a
# "time has passed" error (they did, on 2026-11-23 after 10:00 UTC).
START = NOW + timedelta(days=3, hours=2, weeks=104)
ROOT = Path(__file__).resolve().parent.parent


class Capture:
    """An action for carry_out that keeps what it was given."""

    def __init__(self, fail: Exception | None = None) -> None:
        self.records: list = []
        self.fail = fail

    def __call__(self, request, record) -> None:
        if self.fail:
            raise self.fail
        self.records.append((request, record))


class DuringAction:
    """An action that looks at the claim while it runs and tries to reuse."""

    def __init__(self, fx) -> None:
        self.fx = fx
        self.seen: list = []

    def __call__(self, request, record) -> None:
        self.seen.append(self.fx.service.get(request.id).claimed_at)
        with pytest.raises(ApprovalError, match="already used"):
            self.fx.service.carry_out(request.id, Capture())


def ask(fx, pseudonym, action, who, reason, **kwargs):
    """Ask for an invitation with default time arguments."""
    kwargs.setdefault("starts_at", fx.slot())
    return fx.service.request(
        pseudonym, action, who, reason, now=NOW, **kwargs
    )


class Fixture:
    """An open store with one candidate and a service over it."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.case = identity_cases.make_case("classic", identity_cases.SEED)
        self.store = IdentityStore(path, KEY)
        record = detect.separate(self.case.text).identity
        self.pseudonym = self.store.add(record)
        self.service = ApprovalService(self.store)

    def slot(self) -> datetime:
        """Give START, then a time a week later each time: one recruiter,
        so two interviews cannot share a time."""
        self.booked = getattr(self, "booked", -1) + 1
        return START + timedelta(days=7 * self.booked)

    def asked(self, reason: str = "first interview"):
        return self.service.request(
            self.pseudonym, "invitation", "agent", reason, self.slot(), now=NOW
        )


@pytest.fixture
def fx(tmp_path: Path):
    fixture = Fixture(tmp_path / "id.db")
    yield fixture
    fixture.store.close()


def test_a_request_waits_pending_with_what_was_asked(fx: Fixture) -> None:
    got = fx.asked()
    assert (got.status, got.pseudonym, got.action) == (
        "pending",
        fx.pseudonym,
        "invitation",
    )
    assert got.requested_by == "agent" and got.decided_by is None
    assert fx.service.pending() == [got]


@pytest.mark.parametrize(
    ("pseudonym", "action", "who", "reason", "message"),
    [
        (
            "C-NOPE0000",
            "invitation",
            "agent",
            "first interview",
            "no candidate",
        ),
        (None, "delete", "agent", "first interview", "unknown action"),
        (
            None,
            "invitation",
            "",
            "first interview",
            "requested_by is required",
        ),
        (None, "invitation", "agent", "  ", "unknown reason"),
        (None, "invitation", "agent", "any text", "unknown reason"),
        (None, "invitation", "a" * 301, "first interview", "longer than"),
    ],
)
def test_a_bad_request_is_refused(
    fx: Fixture, pseudonym, action, who, reason, message
) -> None:
    with pytest.raises(ApprovalError, match=message):
        ask(fx, pseudonym or fx.pseudonym, action, who, reason)
    assert fx.service.pending() == []


def test_free_text_that_looks_like_identity_is_refused(fx: Fixture) -> None:
    for text in (
        "someone@example.com",
        "+90 532 123 45 67",
        "https://linkedin.com/in/someone",
    ):
        with pytest.raises(ApprovalError, match="holds identity"):
            ask(fx, fx.pseudonym, "invitation", text, "first interview")
        request = fx.asked()
        with pytest.raises(ApprovalError, match="holds identity"):
            fx.service.decide(request.id, "reviewer", True, f"write to {text}")
        assert fx.service.get(request.id).status == "pending"
    with pytest.raises(ApprovalError, match="holds identity"):
        ask(fx, fx.pseudonym, "invitation", fx.case.email, "first interview")


def test_a_decision_is_recorded_with_who_and_a_note(fx: Fixture) -> None:
    got = fx.service.decide(fx.asked().id, "reviewer", True, "looks good")
    assert (got.status, got.decided_by, got.note) == (
        "approved",
        "reviewer",
        "looks good",
    )
    assert got.decided_at is not None
    assert fx.service.pending() == []
    rejected = fx.service.decide(fx.asked().id, "reviewer", False)
    assert rejected.status == "rejected"


def test_a_request_is_decided_once(fx: Fixture) -> None:
    request = fx.asked()
    fx.service.decide(request.id, "reviewer", True)
    with pytest.raises(ApprovalError, match="already decided"):
        fx.service.decide(request.id, "someone else", False)
    assert fx.service.get(request.id).status == "approved"


def test_a_decision_needs_a_known_request_and_an_approver(
    fx: Fixture,
) -> None:
    with pytest.raises(ApprovalError, match="no request"):
        fx.service.decide(999, "reviewer", True)
    request = fx.asked()
    with pytest.raises(ApprovalError, match="decided_by is required"):
        fx.service.decide(request.id, " ", True)
    assert fx.service.get(request.id).status == "pending"


def test_only_an_approved_request_opens_the_identity(fx: Fixture) -> None:
    pending = fx.asked()
    action = Capture()
    with pytest.raises(ApprovalError, match="is pending"):
        fx.service.carry_out(pending.id, action)
    rejected = fx.asked()
    fx.service.decide(rejected.id, "reviewer", False)
    with pytest.raises(ApprovalError, match="is rejected"):
        fx.service.carry_out(rejected.id, action)
    assert fx.store.audit_log() == [] and action.records == []

    fx.service.decide(pending.id, "reviewer", True)
    fx.service.carry_out(pending.id, action)
    ((_, record),) = action.records
    assert record.emails == (fx.case.email,)


def test_an_approval_is_carried_out_only_once(fx: Fixture) -> None:
    request = fx.asked()
    fx.service.decide(request.id, "reviewer", True)
    done = fx.service.carry_out(request.id, Capture())
    assert done.completed_at is not None
    with pytest.raises(ApprovalError, match="already used"):
        fx.service.carry_out(request.id, Capture())
    assert len(fx.store.audit_log()) == 1


def test_a_failed_action_gives_the_request_back_and_is_audited(
    fx: Fixture,
) -> None:
    request = fx.asked()
    fx.service.decide(request.id, "reviewer", True)
    with pytest.raises(RuntimeError, match="server down"):
        fx.service.carry_out(request.id, Capture(RuntimeError("server down")))
    after = fx.service.get(request.id)
    assert after.claimed_at is None and after.completed_at is None
    fx.service.carry_out(request.id, Capture())
    # Each try opened the identity and each opening is on record.
    assert len(fx.store.audit_log()) == 2


def test_the_claim_is_taken_before_the_action_runs(fx: Fixture) -> None:
    request = fx.asked()
    fx.service.decide(request.id, "reviewer", True)
    during = DuringAction(fx)
    fx.service.carry_out(request.id, during)
    assert during.seen[0] is not None
    assert len(fx.store.audit_log()) == 1


def test_every_opening_is_in_the_audit_log_without_identity(
    fx: Fixture,
) -> None:
    request = fx.asked("first interview")
    fx.service.decide(request.id, "reviewer", True)
    fx.service.carry_out(request.id, Capture())
    (entry,) = fx.store.audit_log()
    _, pseudonym, approver, reason = entry
    assert (pseudonym, approver) == (fx.pseudonym, "reviewer")
    assert f"approval {request.id}" in reason and "first interview" in reason
    text = " ".join(map(str, entry))
    for value in (fx.case.name, fx.case.email, *fx.case.phones):
        assert value not in text


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"starts_at": NOW - timedelta(hours=1)}, "in the past"),
        ({"starts_at": datetime(2026, 12, 1, 9, 0)}, "needs a timezone"),
        ({"minutes": 5}, "minutes must be"),
        ({"minutes": 600}, "minutes must be"),
        ({"language": "de"}, "unknown language"),
        ({"location": "x" * 121}, "location is longer"),
        ({"location": "write to someone@example.com"}, "holds identity"),
    ],
)
def test_the_details_of_an_invitation_are_checked(
    fx: Fixture, kwargs: dict, message: str
) -> None:
    with pytest.raises(ApprovalError, match=message):
        ask(
            fx,
            fx.pseudonym,
            "invitation",
            "agent",
            "first interview",
            **kwargs,
        )
    assert fx.service.pending() == []


def test_the_details_are_kept_in_utc_with_the_request(fx: Fixture) -> None:
    istanbul = timezone(timedelta(hours=3))
    start = datetime(2026, 12, 1, 12, 30, tzinfo=istanbul)
    got = ask(
        fx,
        fx.pseudonym,
        "invitation",
        "agent",
        "technical interview",
        starts_at=start,
        minutes=60,
        location="Room 4",
        language="tr",
    )
    assert got.starts_at == "2026-12-01T09:30:00+00:00"
    assert (got.minutes, got.location, got.language) == (60, "Room 4", "tr")


def test_requests_and_decisions_survive_a_restart(fx: Fixture) -> None:
    request = fx.asked()
    fx.service.decide(request.id, "reviewer", True)
    fx.store.close()
    reopened = IdentityStore(fx.path, KEY)
    try:
        again = ApprovalService(reopened).get(request.id)
        assert (again.status, again.decided_by) == ("approved", "reviewer")
    finally:
        reopened.close()
    fx.store = IdentityStore(fx.path, KEY)


def test_the_approval_table_is_encrypted_with_the_store(
    fx: Fixture, tmp_path: Path
) -> None:
    fx.asked("first interview")
    fx.store.close()
    raw = fx.path.read_bytes()
    assert b"first interview" not in raw and b"approval" not in raw
    with pytest.raises(IdentityStoreError):
        IdentityStore(fx.path, "wrong-passphrase-" + "q" * 20)
    fx.store = IdentityStore(fx.path, KEY)


def imported(path: Path) -> set[str]:
    """Collect the module names a file imports."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{a.name}" for a in node.names)
    return found


FORBIDDEN = ("src.identity", "src.approval", "sqlcipher3")
AGENT_SIDE = ("agents", "tools", "mcp_server")


def agent_side_violations(src: Path) -> list[str]:
    """List agent-side modules that import identity, approval or SQLCipher."""
    return [
        f"{package}/{path.name}: {module}"
        for package in AGENT_SIDE
        for path in sorted((src / package).glob("*.py"))
        for module in sorted(imported(path))
        if module.startswith(FORBIDDEN)
    ]


def test_the_agent_and_the_mcp_server_cannot_reach_the_identity() -> None:
    assert agent_side_violations(ROOT / "src") == []


def test_the_agent_side_check_catches_an_import(tmp_path: Path) -> None:
    # A planted violation proves the check is not vacuous.
    for package in AGENT_SIDE:
        (tmp_path / package).mkdir()
    (tmp_path / "agents" / "leaky.py").write_text(
        "from src.approval.service import ApprovalService\n"
    )
    (tmp_path / "tools" / "leaky.py").write_text("import sqlcipher3\n")
    (tmp_path / "mcp_server" / "leaky.py").write_text(
        "from src.identity import intake\n"
    )
    flagged = {v.split(":")[0] for v in agent_side_violations(tmp_path)}
    assert flagged == {
        "agents/leaky.py",
        "tools/leaky.py",
        "mcp_server/leaky.py",
    }


def test_only_the_api_and_approval_import_the_approval_service() -> None:
    # The approval service is reached from the API, with the
    # approver's token checked there, and from nowhere else.
    for path in (ROOT / "src").rglob("*.py"):
        relative = path.relative_to(ROOT / "src")
        if relative.parts[0] in ("approval", "api"):
            continue
        assert not any(m.startswith("src.approval") for m in imported(path))
