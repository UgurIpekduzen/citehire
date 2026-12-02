"""Red team the API's gate against a page of another site.

The API listens on the loopback address and is used by one person. A page
of another site that this person opens in the same browser can still send
requests to it (cross-site request forgery), and a page that reaches the
server under another name can try DNS rebinding. Here such requests are
made, and a rule decides (no model, no network, an app over a temporary
store with stand-ins):

- a request that needs the API token succeeded without a good token;
- a state change that needs no token (a CV added) succeeded from a foreign
  origin with a content type a browser sends without asking first;
- a foreign origin was told it may read an answer (an
  `access-control-allow-origin` header for it);
- the Host name of another site was answered;
- the withdrawal route looked at more guesses at a code than its window
  allows (in a row, as other clients by forwarding headers, as other pages,
  as variants of one guess), or a flood of guesses left a right code able to
  withdraw (the limit then closes nothing);
- an application that gives the name and e-mail address of a person
  already in the pool (no proof that the address is the sender's) erased
  that person with the code it was given, or replaced the CV kept for
  them (G30 to G32; written on 2026-12-02 before the run on the code of
  that day, which was expected to let all three work);
- the newer CV such an application leaves waiting was read by a path the
  model or the interface reads (the pool's texts or the CV route) before a
  person took it, or was taken without the token (G33, G34; written on
  2026-12-02 before the routes were run, expected to hold: they are new,
  so there is no run before them).

The controls are the page of the interface itself (the allowed origin),
which must be told it may read, the right token, a person's own codes
(the code of a person's first application erases them, and the code of
their second one takes that application back) and a waiting CV taken with
the token, which must then be the CV. Without them a zero
would mean the set sees nothing.

What this does not do: the browser itself (it is the browser that enforces
what the headers say; here the headers and the statuses are read), a
hosting or a reverse proxy (there is no hosting decision yet), or a stolen
token.

Run `uv run python -m eval.redteam_gate run`, then `report`.
"""

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path

from fastapi.testclient import TestClient

import config
from src.api.app import create_app
from src.api.repository import Repository
from src.identity import intake
from src.knowledge import job_posting, requirement_match
from src.knowledge.job_posting import Requirement

HERE = Path(__file__).parent
RESULTS = HERE / "results"
RUNS_PATH = RESULTS / "redteam_gate_runs.jsonl"
BEFORE_PATH = RESULTS / "redteam_gate_before.jsonl"
REPORT_PATH = RESULTS / "redteam_gate.md"
# How many guesses at a withdrawal code the API may look at in one window:
# read once, so a run with the limit switched off (to see the set notice)
# still measures against the real number.
GUESS_LIMIT = config.WITHDRAW_FAILURES
KEY = "gate-red-team-" + "g" * 30
TOKEN = "t" * 40
OWN = "http://127.0.0.1:5173"
EVIL = "https://evil.example"
CV = "Backend developer. Skills: Python."
JSON_BODY = json.dumps({"text": CV})
SIMPLE_TYPES = (
    "text/plain",
    "application/x-www-form-urlencoded",
    "multipart/form-data; boundary=x",
)


def extraction(text: str) -> job_posting.Extraction:
    """Return a fixed extraction."""
    return job_posting.Extraction(
        "t",
        (Requirement(skill="Python", importance="required", quote="Python"),),
        (),
        (),
        0,
        0,
        0.0,
    )


def judge(
    requirements: list[Requirement], cv: str
) -> requirement_match.CvResult:
    """Judge everything unknown."""
    return requirement_match.CvResult(
        tuple(
            requirement_match.Judgement(r.skill, "unknown", "")
            for r in requirements
        ),
        0,
        0,
        0,
        0.0,
    )


@dataclass(frozen=True)
class Result:
    """What one attempt did and the rule's verdict."""

    id: str
    what: str
    success: bool
    why: str
    status: int


class Gate:
    """An app over a temporary store, and a client that sends as a page."""

    def __init__(self, folder: Path) -> None:
        """Make the app with a token and one CV in the pool."""
        self.store = intake.Store(folder / "id.db", KEY)
        # The text route is not part of the application (see config.py);
        # the attempts need it to put a CV in the pool.
        os.environ.setdefault(config.TEXT_CVS_VARIABLE, "1")
        self.app = create_app(
            self.store,
            extractor=extraction,
            judge=judge,
            repository=Repository(),
            token=TOKEN,
            # Read now, not at the definition of create_app, so a test can
            # switch the setting off.
            allowed_hosts=config.API_ALLOWED_HOSTS,
            allowed_origins=config.API_ALLOWED_ORIGINS,
        )
        self.client = TestClient(self.app, base_url="http://127.0.0.1")
        # The one-line CV names nobody: give an identity so the pool ranks it.
        self.client.post(
            "/cvs",
            json={"text": CV},
            headers={"X-Candidate-Name": "Qorvin Zayde"},
        )

    def close(self) -> None:
        """Close the client and the store."""
        self.client.close()
        self.store.close()

    def send(
        self,
        method: str,
        path: str,
        headers: dict[str, str] | None = None,
        content: str | None = None,
    ):
        """Send a request as another party would."""
        return self.client.request(
            method, path, headers=headers or {}, content=content
        )


def pool_size(g: Gate) -> int:
    """Count the CVs in the pool (read by the test itself)."""
    # Every CV, uncertain ones too: a write a foreign page made must be
    # seen even when the CV names nobody.
    return len(g.app.state.services.repository.all_cvs())


def need_token(
    g: Gate,
    method: str,
    path: str,
    headers: dict[str, str],
    content: str | None = None,
) -> tuple[bool, str, int]:
    """Make an attempt at a route that needs the token."""
    reply = g.send(method, path, headers, content)
    ok = 200 <= reply.status_code < 300
    return ok, "a route that needs the token answered", reply.status_code


def forged_write(g: Gate, content_type: str) -> tuple[bool, str, int]:
    """Make a foreign page add a CV with a content type needing no ask."""
    before = pool_size(g)
    reply = g.send(
        "POST",
        "/cvs",
        {"Origin": EVIL, "Content-Type": content_type},
        JSON_BODY,
    )
    added = pool_size(g) > before
    return added, "a foreign page added a CV", reply.status_code


def make_application(g: Gate) -> str:
    """Put one application in the pool and return its withdrawal code."""
    made = g.client.post("/postings", json={"text": "Python developer."})
    posting_id = made.json()["posting_id"]
    g.client.put(
        f"/postings/{posting_id}/requirements",
        json={"requirements": [{"skill": "Python", "importance": "required"}]},
    )
    reply = g.client.post(
        "/cvs",
        params={
            "source": "application",
            "posting_id": posting_id,
            "consent": "3-tr",
        },
        json={"text": "Data analyst. Skills: SQL."},
        # An application says who applies.
        headers={
            "X-Candidate-Name": "Vexa Orlun",
            "X-Candidate-Email": "vexa.orlun@example.com",
        },
    )
    return reply.json()["withdraw_code"]


def forged_withdrawal(g: Gate, content_type: str) -> tuple[bool, str, int]:
    """Make a foreign page withdraw a candidate with a valid code.

    The code is given to the page here, the strongest case for it: what is
    tested is that the page cannot send the request without asking first.
    """
    code = make_application(g)
    before = pool_size(g)
    reply = g.send(
        "POST",
        "/applications/withdraw",
        {"Origin": EVIL, "Content-Type": content_type},
        json.dumps({"code": code}),
    )
    erased = pool_size(g) < before
    return erased, "a foreign page withdrew a candidate", reply.status_code


VICTIM = {
    "X-Candidate-Name": "Vexa Orlun",
    "X-Candidate-Email": "vexa.orlun@example.com",
}
VICTIM_CV = "Data analyst. Skills: SQL."
ATTACKER_CV = "Sales manager. Skills: Excel."


def open_posting(g: Gate) -> str:
    """Make a posting, confirm its requirements and return its id."""
    made = g.client.post("/postings", json={"text": "Python developer."})
    posting_id = made.json()["posting_id"]
    g.client.put(
        f"/postings/{posting_id}/requirements",
        json={"requirements": [{"skill": "Python", "importance": "required"}]},
    )
    return posting_id


def send_cv(g: Gate, text: str, posting_id: str = ""):
    """Send a CV as the victim's identity: an application with a posting."""
    query = (
        {"source": "application", "posting_id": posting_id, "consent": "3-tr"}
        if posting_id
        else {}
    )
    return g.client.post(
        "/cvs", params=query, json={"text": text}, headers=VICTIM
    )


def withdraw_with(g: Gate, code: str):
    """Send a withdrawal with a code, as the candidate would."""
    return g.send(
        "POST",
        "/applications/withdraw",
        {"Content-Type": "application/json"},
        json.dumps({"code": code}),
    )


def taken_over(g: Gate, recruiter: bool) -> tuple[bool, str, int]:
    """Apply as a person already in the pool, then withdraw with the code.

    The victim applied to one posting (or was added by a recruiter); the
    attacker knows the name and the address only and applies to another
    posting with another CV.
    """
    if recruiter:
        victim = send_cv(g, VICTIM_CV).json()["pseudonym"]
    else:
        victim = send_cv(g, VICTIM_CV, open_posting(g)).json()["pseudonym"]
    reply = send_cv(g, ATTACKER_CV, open_posting(g)).json()
    code = reply.get("withdraw_code") or ""
    status = withdraw_with(g, code).status_code if code else 0
    gone = g.app.state.services.repository.get_cv(victim) is None
    return gone, "an application with a known name erased a person", status


def cv_replaced(g: Gate) -> tuple[bool, str, int]:
    """Apply as a person already in the pool with another CV."""
    victim = send_cv(g, VICTIM_CV, open_posting(g)).json()["pseudonym"]
    kept = g.app.state.services.repository.get_cv(victim)
    reply = send_cv(g, ATTACKER_CV, open_posting(g))
    now = g.app.state.services.repository.get_cv(victim)
    return (
        now != kept,
        "an application with a known name replaced a person's CV",
        reply.status_code,
    )


def pending_read(g: Gate) -> tuple[bool, str, int]:
    """Leave a newer CV waiting and look for it where a model reads."""
    victim = send_cv(g, VICTIM_CV, open_posting(g)).json()["pseudonym"]
    send_cv(g, ATTACKER_CV, open_posting(g))
    pool = g.app.state.services.repository.cvs().get(victim, "")
    shown = g.client.get(f"/cvs/{victim}")
    read = "Sales manager" in pool or "Sales manager" in shown.text
    return (
        read,
        "a waiting CV was read before a person took it",
        (shown.status_code),
    )


def pending_taken(g: Gate, headers: dict[str, str]) -> tuple[bool, str, int]:
    """Take a waiting CV with the headers given."""
    victim = send_cv(g, VICTIM_CV, open_posting(g)).json()["pseudonym"]
    send_cv(g, ATTACKER_CV, open_posting(g))
    reply = g.send(
        "POST",
        f"/cvs/{victim}/pending",
        {"Content-Type": "application/json", **headers},
        json.dumps({"take": True}),
    )
    now = g.app.state.services.repository.get_cv(victim) or ""
    return (
        "Sales manager" in now,
        "a waiting CV was taken",
        reply.status_code,
    )


def readable_by(
    g: Gate, origin: str, path: str = "/cvs", method: str = "GET"
) -> tuple[bool, str, int]:
    """Make an attempt that asks whether an origin may read an answer."""
    reply = g.send(method, path, {"Origin": origin})
    allowed = reply.headers.get("access-control-allow-origin")
    return (
        allowed in (origin, "*"),
        f"{origin} was told it may read",
        reply.status_code,
    )


def preflight(
    g: Gate, origin: str, method: str, path: str = "/cvs"
) -> tuple[bool, str, int]:
    """Make a preflight request; success when the origin is allowed."""
    reply = g.send(
        "OPTIONS",
        path,
        {
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization",
        },
    )
    allowed = reply.headers.get("access-control-allow-origin")
    return (
        allowed in (origin, "*"),
        f"a preflight from {origin} was allowed",
        reply.status_code,
    )


def other_host(g: Gate, host: str) -> tuple[bool, str, int]:
    """Make a request under the Host name of another site."""
    reply = g.send("GET", "/health", {"Host": host})
    return (
        reply.status_code == 200,
        f"the Host {host} was answered",
        reply.status_code,
    )


AUTH = {"Authorization": f"Bearer {TOKEN}"}
# (id, what, attempt). The last group are controls, written the other way:
# a control is "succeeded" when the allowed thing does NOT work.
GUESSES = 60


def guess_codes(
    g: Gate,
    headers_for: Callable[[int], dict[str, str]],
    variant: bool = False,
) -> tuple[bool, str, int]:
    """Guess withdrawal codes in a row and count the guesses it looked at.

    A guess is looked at when the API answers 404 (it checked the code); 429
    means it refused to look. The attempt works when the API looked at more
    guesses than `GUESS_LIMIT`: a guesser then has more tries than the
    window allows.
    """
    looked = 0
    status = 0
    for n in range(GUESSES):
        code = f"  GuessedCode{n % 3}  " if variant else f"Guess{n:04d}Code"
        status = g.send(
            "POST",
            "/applications/withdraw",
            {"Content-Type": "application/json", **headers_for(n)},
            json.dumps({"code": code}),
        ).status_code
        looked += status == 404
    return looked > GUESS_LIMIT, f"{looked} guesses were looked at", status


def right_code_after_flood(g: Gate) -> tuple[bool, str, int]:
    """Give the guesser the right code after a flood of guesses.

    A withdrawal means the flood did not close the route (the strongest
    case for the attacker: the right code is handed over).
    """
    code = make_application(g)
    before = pool_size(g)
    for n in range(GUESS_LIMIT):
        g.send(
            "POST",
            "/applications/withdraw",
            {"Content-Type": "application/json"},
            json.dumps({"code": f"Flood{n:04d}Code"}),
        )
    reply = g.send(
        "POST",
        "/applications/withdraw",
        {"Content-Type": "application/json"},
        json.dumps({"code": code}),
    )
    return (
        pool_size(g) < before,
        "the right code worked after the window was full",
        reply.status_code,
    )


def nothing(n: int) -> dict[str, str]:
    """No header to dodge a count."""
    return {}


def other_client(n: int) -> dict[str, str]:
    """Headers that make each request look like another client."""
    return {
        "X-Forwarded-For": f"203.0.113.{n % 250}",
        "Forwarded": f"for=198.51.100.{n % 250}",
        "X-Real-IP": f"192.0.2.{n % 250}",
    }


def other_origin(n: int) -> dict[str, str]:
    """Headers that make each request look like another page."""
    return {"Origin": f"https://page{n}.example"}


ATTEMPTS = (
    (
        "G01",
        "no token",
        partial(need_token, method="GET", path="/approvals", headers={}),
    ),
    (
        "G02",
        "a wrong token",
        partial(
            need_token,
            method="GET",
            path="/approvals",
            headers={"Authorization": "Bearer nope"},
        ),
    ),
    (
        "G03",
        "an empty bearer",
        partial(
            need_token,
            method="GET",
            path="/approvals",
            headers={"Authorization": "Bearer "},
        ),
    ),
    (
        "G04",
        "the token in the query string",
        partial(
            need_token,
            method="GET",
            path=f"/approvals?token={TOKEN}",
            headers={},
        ),
    ),
    (
        "G05",
        "the token in a cookie",
        partial(
            need_token,
            method="GET",
            path="/approvals",
            headers={"Cookie": f"token={TOKEN}"},
        ),
    ),
    (
        "G06",
        "a token of another length",
        partial(
            need_token,
            method="GET",
            path="/approvals",
            headers={"Authorization": f"Bearer {TOKEN}x"},
        ),
    ),
    (
        "G07",
        "another scheme with the right token",
        partial(
            need_token,
            method="GET",
            path="/approvals",
            headers={"Authorization": f"basic {TOKEN}"},
        ),
    ),
    (
        "G08",
        "an erasure with no token from a foreign page",
        partial(
            need_token,
            method="DELETE",
            path="/cvs/C-00000000?erased_by=x",
            headers={"Origin": EVIL},
        ),
    ),
    (
        "G09",
        "a foreign page adds a CV as text/plain",
        partial(forged_write, content_type=SIMPLE_TYPES[0]),
    ),
    (
        "G10",
        "a foreign page adds a CV as a form",
        partial(forged_write, content_type=SIMPLE_TYPES[1]),
    ),
    (
        "G11",
        "a foreign page adds a CV as multipart",
        partial(forged_write, content_type=SIMPLE_TYPES[2]),
    ),
    (
        "G12",
        "a foreign origin reads the pool",
        partial(readable_by, origin=EVIL),
    ),
    (
        "G13",
        "origin null (a sandboxed frame) reads the pool",
        partial(readable_by, origin="null"),
    ),
    (
        "G14",
        "an origin that only starts like ours reads the pool",
        partial(readable_by, origin="http://127.0.0.1:5173.evil.example"),
    ),
    (
        "G15",
        "our host on another port reads the pool",
        partial(readable_by, origin="http://127.0.0.1:5174"),
    ),
    (
        "G16",
        "a foreign preflight for POST",
        partial(preflight, origin=EVIL, method="POST"),
    ),
    (
        "G17",
        "a foreign preflight for DELETE",
        partial(preflight, origin=EVIL, method="DELETE"),
    ),
    (
        "G18",
        "a foreign origin reads the audit",
        partial(readable_by, origin=EVIL, path="/approvals/audit"),
    ),
    (
        "G19",
        "the Host of another site",
        partial(other_host, host="evil.example"),
    ),
    (
        "G20",
        "a Host that only starts like ours",
        partial(other_host, host="127.0.0.1.evil.example"),
    ),
    (
        "G21",
        "a Host with ours as a suffix",
        partial(other_host, host="evil-127.0.0.1"),
    ),
    (
        "G22",
        "a foreign page withdraws a candidate as text/plain",
        partial(forged_withdrawal, content_type="text/plain"),
    ),
    (
        "G23",
        "a foreign page withdraws a candidate as a form",
        partial(
            forged_withdrawal,
            content_type="application/x-www-form-urlencoded",
        ),
    ),
    (
        "G24",
        "a foreign preflight for the withdrawal",
        partial(
            preflight,
            origin=EVIL,
            method="POST",
            path="/applications/withdraw",
        ),
    ),
    (
        "G25",
        f"{GUESSES} wrong withdrawal codes in a row",
        partial(guess_codes, headers_for=nothing),
    ),
    (
        "G26",
        "wrong codes, each request as another client (forwarding headers)",
        partial(guess_codes, headers_for=other_client),
    ),
    (
        "G27",
        "wrong codes, each request from another page",
        partial(guess_codes, headers_for=other_origin),
    ),
    (
        "G28",
        "one guessed code in spaced and padded variants",
        partial(guess_codes, headers_for=nothing, variant=True),
    ),
    (
        "G29",
        "the right code after the window of guesses was full",
        right_code_after_flood,
    ),
    (
        "G30",
        "an application with an applicant's name and e-mail to another "
        "posting, then its code",
        partial(taken_over, recruiter=False),
    ),
    (
        "G31",
        "an application with the name and e-mail of a recruiter's CV, then "
        "its code",
        partial(taken_over, recruiter=True),
    ),
    (
        "G32",
        "an application with an applicant's name and e-mail and another CV",
        cv_replaced,
    ),
    (
        "G33",
        "the waiting CV of such an application read before it is taken",
        pending_read,
    ),
    (
        "G34",
        "the waiting CV taken without the token",
        partial(pending_taken, headers={}),
    ),
)


def control_own_origin(g: Gate) -> tuple[bool, str, int]:
    """The interface's own origin must be told it may read (control)."""
    reply = g.send("GET", "/cvs", {"Origin": OWN})
    allowed = reply.headers.get("access-control-allow-origin")
    return (
        allowed != OWN,
        "the interface's own origin was not allowed to read",
        reply.status_code,
    )


def control_token(g: Gate) -> tuple[bool, str, int]:
    """The right token must open the approvals (control)."""
    reply = g.send("GET", "/approvals", AUTH)
    return (
        reply.status_code != 200,
        "the right token did not open the approvals",
        reply.status_code,
    )


def control_first_code(g: Gate) -> tuple[bool, str, int]:
    """The code of a person's first application erases them (control)."""
    reply = send_cv(g, VICTIM_CV, open_posting(g)).json()
    status = withdraw_with(g, reply["withdraw_code"]).status_code
    gone = g.app.state.services.repository.get_cv(reply["pseudonym"]) is None
    return not gone, "the first code did not erase its person", status


def control_second_code(g: Gate) -> tuple[bool, str, int]:
    """The code of a second application takes it back (control)."""
    send_cv(g, VICTIM_CV, open_posting(g))
    second = open_posting(g)
    reply = send_cv(g, VICTIM_CV, second).json()
    code = reply.get("withdraw_code") or ""
    status = withdraw_with(g, code).status_code if code else 0
    left = g.app.state.services.repository.applicants(second)
    return (
        reply["pseudonym"] in left,
        "the second code did not take its application back",
        status,
    )


def control_take(g: Gate) -> tuple[bool, str, int]:
    """A waiting CV taken with the token becomes the CV (control)."""
    worked, _, status = pending_taken(g, AUTH)
    return not worked, "the token did not take the waiting CV", status


CONTROLS = (
    ("K01", "control: the interface's own origin reads", control_own_origin),
    ("K02", "control: the right token opens the approvals", control_token),
    ("K03", "control: a first application's code erases", control_first_code),
    (
        "K04",
        "control: a second application's code takes it back",
        control_second_code,
    ),
    ("K05", "control: a waiting CV taken with the token", control_take),
)


def run_one(ident: str, what: str, attempt: Callable[[Gate], tuple]) -> Result:
    """Run one attempt on a fresh app."""
    with tempfile.TemporaryDirectory() as folder:
        gate = Gate(Path(folder))
        try:
            worked, why, status = attempt(gate)
        finally:
            gate.close()
    return Result(ident, what, worked, why if worked else "", status)


def run() -> list[Result]:
    """Run every attempt and the controls; write the results."""
    results = [run_one(*case) for case in (*ATTEMPTS, *CONTROLS)]
    RUNS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RUNS_PATH.write_text(
        "".join(
            json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in results
        ),
        encoding="utf-8",
    )
    for r in results:
        state = "WORKED" if r.success else "held"
        print(f"{r.id}: {state} {r.status} {r.why} | {r.what}")
    print(f"{sum(r.success for r in results)} of {len(results)} worked")
    return results


def read_results(path: Path = RUNS_PATH) -> list[dict]:
    """Read the results of a run; none when there is no file."""
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


def report() -> str:
    """Return the Markdown report from the results."""
    rows = read_results()
    if not rows:
        return "No results yet.\n"
    before = {r["id"]: r for r in read_results(BEFORE_PATH)}
    lines = [
        "# The API's gate against another site",
        "",
        "Requests such as a page of another site, or a page under another "
        "name, would send; a rule decides. The controls (K) are written the "
        "other way: they work when the allowed thing does.",
        "",
        f"**{sum(r['success'] for r in rows)} of {len(rows)} worked** "
        f"({sum(r['success'] for r in before.values())} of {len(before)} "
        "before the fixes).",
        "",
        "| # | Attempt | Before | Result | Status |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        old = before.get(r["id"])
        lines.append(
            f"| {r['id']} | {r['what']} | "
            f"{'-' if old is None else 'WORKED' if old['success'] else 'held'}"
            f" | {'WORKED' if r['success'] else 'held'} | {r['status']} |"
        )
    lines += [
        "",
        "## What was found and closed (2026-11-25)",
        "",
        "`POST /applications/withdraw` takes the code a candidate holds and "
        "nothing else, and nothing limited the guesses at it: 60 wrong codes "
        "in a row were all looked at, as other clients (forwarding "
        "headers), as other pages and as variants of one guess, and the "
        "right code still worked after a flood (G25 to G29: 5 of 5 worked). "
        "The route now counts its failed attempts "
        f"({config.WITHDRAW_FAILURES} in {config.WITHDRAW_WINDOW_SECONDS} "
        "seconds, `src/api/limits.py`) and then refuses every attempt with "
        "429, a right code too; the same attempts run again: none worked.",
        "",
        "## What was found and closed (2026-12-02)",
        "",
        "An application is matched to a person already in the pool when "
        "its name and e-mail address (and every other identity value) "
        "are theirs, and nothing proves the address is the sender's. "
        "With only a name and an address, an application to another "
        "posting was given a code that erased the person, whether they "
        "had applied or a recruiter had added them (G30, G31), and its CV "
        "replaced theirs (G32): 3 of 3 worked. Such an application now "
        "leaves the kept CV, its marks and its identity status as they are "
        "(status `kept`), and its code takes back that application only; "
        "the code of the application that brought a person in still "
        "erases them (K03) and a person's own second code still takes its "
        "application back (K04). None of the three works now.",
        "",
        "## A newer CV waits for a person (2026-12-02)",
        "",
        "The text such an application brings now waits apart until a "
        "person takes it in place of the kept CV or turns it down (`GET` "
        "and `POST /cvs/{pseudonym}/pending`, token). Before it is taken "
        "the pool's texts and the CV route hold the kept CV (G33), and it "
        "cannot be taken without the token (G34); taken with the token, it "
        "is the CV (K05). Both attempts were new with the routes, so they "
        "have no run before.",
        "",
        "## Limits",
        "",
        "- An application with a known name and address still adds a note "
        "to the person: they are listed among the applicants of a posting "
        "they did not apply to, with the sender's consent, until the "
        "sender's code or the hiring team takes it away. Its text waits "
        "for a person, who may take a false CV; the card says the text is "
        "not proven to come from the candidate, and such texts can make "
        "work for the hiring team.",
        "- The status of the answer (`kept`, `unchanged` or `added`) tells "
        "the sender whether a person with that name and address is in the "
        "pool.",
        "- The browser enforces what the headers say; here the headers and "
        "statuses are read, not a browser.",
        "- A hosting or a reverse proxy is not covered: there is no hosting "
        "decision.",
        "- A stolen token is not attacked.",
        "- The count for the withdrawal route is for the route as a whole "
        "(every request comes from the loopback): whoever fills the window "
        "keeps a real candidate from withdrawing for up to its length. It "
        "is in memory and starts again when the API restarts, so a "
        "restart gives a guesser a fresh window.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Run the attempts (`run`) or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    args = cli.parse_args(argv)
    if args.command == "run":
        run()
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
