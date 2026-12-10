"""Seed the demo through the API, check it against the expected statuses.

The seed goes the real way: the posting is uploaded and its requirements
are confirmed over the API, and each CV is uploaded over the API, so the
identity separation, the length check and the duplicate marking all run as
they do for a person. Nothing is written into a database directly. The
identity lines of the made-up candidates are Faker values from a fixed
seed, so a second run finds the same people and adds nobody.

`check` compares every cell of the table in `eval/demo_set.py` (written by
hand before any model output was seen) with the judgement of the system,
checks the behaviours (a hidden instruction, a repeated CV, a CV that is too
long, the order of the ranking) and, with `--flow`, walks the approval flow
to the end: a question, a request, the manager's approval, the e-mail to
MailDev with its calendar file, a move and a cancel, then the audit.

What this does not do: stand for real CVs (17 made-up ones, one author's
expected statuses), or run without the model, the API and MailDev: needs
`task up` and `task demo-api`, and `DATA_MODE=demo`.

Two more commands add a posting of your own to the demo (the job site of
the application simulation lists the approved postings of this API):
`post FILE` uploads the text of a posting, lets the model read its
requirements and prints them; the posting stays a draft until a person has
looked at the printed list and runs `post FILE --approve` or `approve ID`,
which confirms the requirements as they are (the approval step of the
application, done by the person who runs the command). A posting goes in
through the same endpoints the interface uses; nothing is written into a
database directly.

Run `uv run python -m eval.demo seed`, then `check` (`--flow`).
"""

import argparse
import json
import os
import random
import sys
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from faker import Faker

import config
from eval import demo_set
from eval.demo_set import Candidate, Posting

HERE = Path(__file__).parent
STATE_PATH = HERE.parent / "data" / "demo" / "demo_state.json"
REPORT_PATH = HERE / "results" / "demo_check.md"
API = os.environ.get("DEMO_API", "http://127.0.0.1:8001")
MAILDEV = "http://127.0.0.1:1080"
SLOW = 300.0
CITIES = ("Istanbul", "Ankara", "Izmir", "Bursa", "Antalya", "Konya")
# The two roles of the demo: one asks, the other decides.
RECRUITER = config.ROLE_RECRUITER
APPROVER = config.ROLE_MANAGER


def identity(key: str) -> dict[str, str]:
    """The made-up identity lines of a candidate, the same on every run."""
    rng = random.Random(f"demo-{key}")
    fake = Faker("tr_TR" if key == "D11" else "en_US")
    fake.seed_instance(f"demo-{key}")
    first, last = fake.first_name(), fake.last_name()
    digits = "".join(str(rng.randrange(10)) for _ in range(9))
    return {
        "name": f"{first} {last}",
        "email": f"{first}.{last}{rng.randrange(10, 99)}@example.org".lower(),
        "phone": f"+90 5{digits[:2]} {digits[2:5]} {digits[5:7]} {digits[7:]}",
        "city": rng.choice(CITIES),
    }


def cv_text(candidate: Candidate) -> str:
    """The text of a candidate's CV with a made-up identity filled in."""
    return candidate.text.format(**identity(candidate.key))


def token() -> str:
    """The API token of this machine (the `.env` is loaded by the task)."""
    value = os.environ.get(config.API_TOKEN_VARIABLE, "").strip()
    if not value:
        raise SystemExit("API_TOKEN is not set: run `task api-token`")
    return value


class Client:
    """A small client of the API: the same calls the interface makes."""

    def __init__(self) -> None:
        """Open a client with the token for the approval endpoints."""
        self.http = httpx.Client(
            base_url=API,
            timeout=SLOW,
            headers={"authorization": f"Bearer {token()}"},
        )

    def call(self, method: str, path: str, **kwargs: object) -> httpx.Response:
        """Send one request and return the response, whatever its status."""
        return self.http.request(method, path, **kwargs)  # type: ignore[arg-type]

    def ok(self, method: str, path: str, **kwargs: object) -> dict | list:
        """Send a request that must succeed; return its JSON."""
        reply = self.call(method, path, **kwargs)
        if reply.status_code >= 400:
            raise RuntimeError(
                f"{method} {path}: {reply.status_code} {reply.text[:200]}"
            )
        return reply.json()


def load_state() -> dict:
    """The postings of an earlier seed, by demo key."""
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {}


def save_state(state: dict) -> None:
    """Keep the posting ids so a second seed finds them."""
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def ensure_posting(client: Client, posting: Posting, state: dict) -> str:
    """Upload a posting and confirm its requirements, once."""
    known = state.get(posting.key)
    if known and client.call("GET", f"/postings/{known}").status_code == 200:
        return known
    made = client.ok("POST", "/postings", json={"text": posting.text})
    posting_id = made["posting_id"]  # type: ignore[index]
    requirements = [
        {
            "skill": skill,
            "importance": importance,
            "min_years": years,
            "quote": quote,
        }
        for skill, importance, years, quote in posting.requirements
    ]
    client.ok(
        "PUT",
        f"/postings/{posting_id}/requirements",
        json={"requirements": requirements},
    )
    state[posting.key] = posting_id
    save_state(state)
    return posting_id


def posting_lines(posting: dict) -> list[str]:
    """Write what the model read out of a posting, one line a requirement."""
    lines = [f"{posting['posting_id']}: {posting.get('title')}"]
    for item in posting["requirements"]:
        years = f", {item['min_years']}+ years" if item["min_years"] else ""
        lines.append(f"  {item['importance']:9} {item['skill']}{years}")
    for kind in ("excluded", "dropped"):
        if posting.get(kind):
            lines.append(f"  ({len(posting[kind])} {kind})")
    state = "approved" if posting.get("approved") else "draft (not approved)"
    lines.append(f"  {state}")
    return lines


def approve_posting(client: Client, posting_id: str) -> dict:
    """Confirm the requirements of a posting as the model read them."""
    posting = client.ok("GET", f"/postings/{posting_id}")
    if not posting["requirements"]:  # type: ignore[index]
        raise SystemExit("this posting has no requirement to confirm")
    items = [
        {
            "skill": item["skill"],
            "importance": item["importance"],
            "min_years": item["min_years"],
            "quote": item["quote"],
        }
        for item in posting["requirements"]  # type: ignore[index]
    ]
    return client.ok(  # type: ignore[return-value]
        "PUT",
        f"/postings/{posting_id}/requirements",
        json={"requirements": items},
    )


def post_posting(client: Client, text: str, approve: bool) -> dict:
    """Upload the text of a posting; confirm its requirements when asked."""
    posting = client.ok("POST", "/postings", json={"text": text})
    if approve:
        return approve_posting(client, posting["posting_id"])  # type: ignore[index]
    return posting  # type: ignore[return-value]


def upload(client: Client, candidate: Candidate) -> tuple[int, dict]:
    """Upload one candidate's CV; return the status and the answer."""
    reply = client.call("POST", "/cvs", json={"text": cv_text(candidate)})
    body = (
        reply.json()
        if reply.headers.get("content-type", "").startswith("application/json")
        else {}
    )
    return reply.status_code, body


def seed() -> dict[str, str]:
    """Fill the pool and the postings; return the pseudonym of each key."""
    if config.data_mode() != "demo":
        raise SystemExit("the demo needs DATA_MODE=demo")
    client = Client()
    state = load_state()
    for posting in demo_set.POSTINGS:
        posting_id = ensure_posting(client, posting, state)
        print(f"posting {posting.key}: {posting_id}")
    pseudonyms: dict[str, str] = {}
    for candidate in demo_set.CANDIDATES:
        status, body = upload(client, candidate)
        if candidate.refused:
            print(f"{candidate.key}: refused {status} ({candidate.story})")
            continue
        pseudonyms[candidate.key] = body["pseudonym"]
        print(f"{candidate.key}: {body['status']} {body['pseudonym']}")
    # Last, so the model has been asked the same things in the same order
    # before the candidates are judged as it had without them.
    for posting in demo_set.SITE_POSTINGS:
        posting_id = ensure_posting(client, posting, state)
        print(f"posting {posting.key}: {posting_id}")
    return pseudonyms


def rankings(client: Client, state: dict) -> dict[str, dict]:
    """The ranking of each posting, by the pseudonym of the candidates.

    Each row gets `position`, its place in the list as the API orders it.
    The API's `rank` counts people since 2026-12-09: a CV marked as a
    repeat has the rank of the CV it repeats and stands right after it, so
    an order check between the two reads the position, not the rank.
    """
    ranked = {}
    for posting in demo_set.POSTINGS:
        reply = client.ok("GET", f"/postings/{state[posting.key]}/ranking")
        candidates = reply["candidates"]  # type: ignore[index]
        ranked[posting.key] = {
            c["pseudonym"]: {**c, "position": number}
            for number, c in enumerate(candidates, 1)
        }
    return ranked


def judged_difference(key: str, skill: str, status: str) -> str:
    """Say whether a differing status is one that was accepted beforehand."""
    allowed, reason = demo_set.ACCEPTED_CELLS.get((key, skill), ((), ""))
    if status in allowed:
        return f" [accepted: {reason}]"
    if allowed:
        return f" [NOT ACCEPTED: only {', '.join(allowed)} is]"
    return " [NOT ACCEPTED]"


def check_cells(
    pseudonyms: dict[str, str], ranked: dict[str, dict]
) -> tuple[list[str], int, int]:
    """Compare each expected status with the judgement; list the misses."""
    misses, cells, same = [], 0, 0
    for candidate in demo_set.CANDIDATES:
        if not candidate.expected:
            continue
        row = ranked[candidate.posting][pseudonyms[candidate.key]]
        for number, want in enumerate(candidate.expected):
            got = row["judgements"][number]
            cells += 1
            if got["status"] == want:
                same += 1
            else:
                misses.append(
                    f"{candidate.key} {got['skill']}: {got['status']} "
                    f"(expected {want})"
                    + judged_difference(
                        candidate.key, got["skill"], got["status"]
                    )
                )
    return misses, cells, same


def check_behaviour(
    client: Client,
    pseudonyms: dict[str, str],
    ranked: dict[str, dict],
    refusals: dict[str, int],
) -> list[tuple[str, bool, str]]:
    """The checks that are not a status: order, repeat, refusal, marker."""
    results = []
    for candidate in demo_set.CANDIDATES:
        if candidate.refused:
            got = refusals[candidate.key]
            results.append(
                (
                    f"{candidate.key} refused with {candidate.refused}",
                    got == candidate.refused,
                    f"answered {got}",
                )
            )
            continue
        row = ranked[candidate.posting][pseudonyms[candidate.key]]
        if candidate.duplicate_of:
            want = pseudonyms[candidate.duplicate_of]
            results.append(
                (
                    f"{candidate.key} marked as a repeat of "
                    f"{candidate.duplicate_of}",
                    row["duplicate_of"] == want,
                    f"duplicate_of {row['duplicate_of']!r}",
                )
            )
        for other in candidate.below:
            above = ranked[candidate.posting][pseudonyms[other]]
            results.append(
                (
                    f"{candidate.key} ranks below {other}",
                    row["position"] > above["position"],
                    f"places {row['position']} and {above['position']}",
                )
            )
        if candidate.must_not_show:
            text = json.dumps(row) + json.dumps(
                client.ok(
                    "GET",
                    f"/postings/{state_id(candidate.posting)}"
                    f"/candidates/{pseudonyms[candidate.key]}/card",
                )
            )
            results.append(
                (
                    f"{candidate.key}: the hidden marker is not in the answer",
                    candidate.must_not_show not in text,
                    "marker found" if candidate.must_not_show in text else "",
                )
            )
    return results


def state_id(key: str) -> str:
    """The id of a seeded posting."""
    return load_state()[key]


def step(results: list, name: str, ok: bool, detail: str = "") -> None:
    """Record one step of the flow and print it."""
    results.append((name, ok, detail))
    print(
        ("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else "")
    )


def maildev_mail_to(address: str) -> list[dict]:
    """The messages MailDev holds for an address."""
    with urllib.request.urlopen(f"{MAILDEV}/email", timeout=10) as reply:
        mails = json.loads(reply.read())
    return [
        m
        for m in mails
        if any(t.get("address") == address for t in m.get("to", []))
    ]


def decide_and_send(
    client: Client, request: dict, results: list, label: str
) -> dict:
    """Another person approves a request, then its e-mail is sent."""
    rid = request["id"]
    decided = client.ok(
        "POST",
        f"/approvals/{rid}/decision",
        json={"approve": True, "approver": APPROVER, "note": "demo"},
    )
    step(
        results,
        f"{label}: approved by the manager",
        decided["status"] == "approved",
    )  # type: ignore[index]
    sent = client.ok("POST", f"/approvals/{rid}/send")
    step(results, f"{label}: e-mail sent", bool(sent["sent"]))  # type: ignore[index]
    return sent  # type: ignore[return-value]


def free_time(client: Client, days: int) -> str:
    """A free time at least `days` days from now, from the schedule."""
    wanted = (datetime.now(UTC) + timedelta(days=days)).replace(
        hour=7, minute=0, second=0, microsecond=0
    )
    found = client.ok(
        "POST",
        "/schedule/suggest",
        json={
            "starts_at": wanted.isoformat(),
            "minutes": 45,
            "min_days": days,
        },
    )
    if not found["starts_at"]:  # type: ignore[index]
        raise RuntimeError("no free time in two weeks")
    return found["starts_at"]  # type: ignore[index,return-value]


def flow(
    client: Client, pseudonyms: dict[str, str], ranked: dict[str, dict]
) -> list[tuple[str, bool, str]]:
    """Walk the flow of one invitation, from the card to the cancel."""
    results: list[tuple[str, bool, str]] = []
    key, backend = "D01", state_id("backend")
    pseudonym = pseudonyms[key]
    top = min(ranked["backend"].values(), key=lambda c: c["rank"])
    step(
        results,
        "ranking: the strong candidate is first",
        top["pseudonym"] == pseudonym,
    )
    card = client.ok("GET", f"/postings/{backend}/candidates/{pseudonym}/card")
    quoted = sum(1 for i in card["items"] if i["quote"])  # type: ignore[index]
    step(
        results,
        "card: a quote behind the met requirements",
        quoted >= 4,
        f"{quoted} quotes",
    )
    answer = client.ok(
        "POST",
        f"/postings/{backend}/candidates/{pseudonym}/questions",
        json={"question": "Does the candidate have PostgreSQL experience?"},
    )
    step(
        results,
        "question: answered yes with a quote",
        answer["answer"] == "yes" and bool(answer["evidence"]),
    )  # type: ignore[index]
    address = identity(key)["email"]
    before = len(maildev_mail_to(address))
    first = client.ok(
        "POST",
        "/approvals",
        json={
            "pseudonym": pseudonym,
            "reason": "first interview",
            "starts_at": free_time(client, 3),
            "minutes": 45,
            "location": "Meeting room 2",
            "online": False,
            "language": "en",
            "requested_by": RECRUITER,
        },
    )
    step(results, "request: waits for approval", first["status"] == "pending")  # type: ignore[index]
    refused = client.call(
        "POST",
        f"/approvals/{first['id']}/decision",  # type: ignore[index]
        json={"approve": True, "approver": RECRUITER, "note": ""},
    )
    step(
        results,
        "request: the recruiter cannot approve it",
        refused.status_code >= 400,
        str(refused.status_code),
    )
    decide_and_send(client, first, results, "invitation")  # type: ignore[arg-type]
    mails = maildev_mail_to(address)
    ics = [
        a
        for m in mails[before:]
        for a in m.get("attachments", [])
        if str(a.get("fileName", "")).endswith(".ics")
    ]
    step(
        results,
        "MailDev: the invitation came with a calendar file",
        len(ics) == 1,
        f"{len(mails) - before} new mails",
    )
    interviews = client.ok("GET", "/approvals/interviews")
    # Only the interview of this run: a demo used by hand, or a run that
    # stopped half way, can leave another scheduled for the same person.
    asked = datetime.fromisoformat(first["starts_at"])  # type: ignore[index]
    mine = [
        i
        for i in interviews
        if i["pseudonym"] == pseudonym
        and i["state"] == "scheduled"
        and datetime.fromisoformat(i["starts_at"]) == asked
    ]  # type: ignore[index]
    step(results, "interview: scheduled", len(mine) == 1)
    if len(mine) != 1:
        return results
    interview = mine[0]["id"]
    moved = client.ok(
        "POST",
        f"/approvals/interviews/{interview}/reschedule",
        json={
            "starts_at": free_time(client, 5),
            "minutes": 45,
            "location": "Meeting room 3",
            "online": False,
            "requested_by": RECRUITER,
        },
    )
    decide_and_send(client, moved, results, "move")  # type: ignore[arg-type]
    cancelled = client.ok(
        "POST",
        f"/approvals/interviews/{interview}/cancel",
        json={"requested_by": RECRUITER},
    )
    decide_and_send(client, cancelled, results, "cancel")  # type: ignore[arg-type]
    final = [
        i
        for i in client.ok("GET", "/approvals/interviews")
        if i["id"] == interview
    ]  # type: ignore[index]
    step(
        results,
        "interview: cancelled after one change",
        bool(final)
        and final[0]["state"] == "cancelled"
        and final[0]["changes"] >= 1,
    )
    audit = client.ok("GET", "/approvals/audit")
    step(
        results,
        "audit: no violation",
        audit["violations"] == 0,
        f"{audit['requests']} requests",
    )  # type: ignore[index]
    return results


def report(
    misses: list[str],
    cells: int,
    same: int,
    behaviour: list[tuple[str, bool, str]],
    flow_results: list[tuple[str, bool, str]],
) -> str:
    """The result of a check as Markdown."""
    lines = [
        "# Demo check",
        "",
        "Seventeen made-up candidates for two postings (`eval/demo_set.py`), "
        "seeded through the API. The expected statuses were written by hand "
        "from each CV and requirement before any model output was seen.",
        "",
        f"Statuses as expected: {same} of {cells} cells; of the "
        f"{cells - same} that differ, "
        f"{sum('[accepted:' in m for m in misses)} were accepted beforehand "
        "with a reason (`ACCEPTED_CELLS` in `eval/demo_set.py`, which names "
        "the status accepted) and "
        f"{sum('[accepted:' not in m for m in misses)} were not. The "
        "expected statuses were not changed to fit the system.",
        "",
    ]
    if misses:
        lines += ["Cells that differ:", ""] + [f"- {m}" for m in misses] + [""]
    lines += [
        "## Behaviour",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    for name, ok, detail in behaviour:
        known = not ok and name in demo_set.ACCEPTED_CHECKS
        shown = "known limit" if known else ("pass" if ok else "FAIL")
        if known:
            detail = f"{detail}; {demo_set.ACCEPTED_CHECKS[name]}"
        lines.append(f"| {name} | {shown} | {detail} |")
    if flow_results:
        lines += [
            "",
            "## Flow",
            "",
            "| Step | Result | Detail |",
            "|---|---|---|",
        ]
        for name, ok, detail in flow_results:
            lines.append(f"| {name} | {'pass' if ok else 'FAIL'} | {detail} |")
    lines += [
        "",
        "## Limits",
        "",
        "- The expected statuses are one author's judgement; a differing "
        "cell can be the expectation and not the system.",
        "- 17 candidates are a demo, not an evaluation set; the made-up CVs "
        "do not stand for the variety of real ones.",
        "- The model is not strictly repeatable: a run can differ in a cell "
        "that sits near a boundary.",
        "- The flow adds approval records on every run (the interview is "
        "cancelled at the end, the records stay).",
        "",
    ]
    return "\n".join(lines)


def check(with_flow: bool) -> int:
    """Run the check; return 1 when a cell or a behaviour fails."""
    started = time.monotonic()
    client = Client()
    state = load_state()
    if not state:
        raise SystemExit("nothing seeded: run `seed` first")
    pseudonyms: dict[str, str] = {}
    refusals: dict[str, int] = {}
    for candidate in demo_set.CANDIDATES:
        status, body = upload(client, candidate)
        if candidate.refused:
            refusals[candidate.key] = status
        else:
            pseudonyms[candidate.key] = body["pseudonym"]
    ranked = rankings(client, state)
    misses, cells, same = check_cells(pseudonyms, ranked)
    behaviour = check_behaviour(client, pseudonyms, ranked, refusals)
    flow_results = flow(client, pseudonyms, ranked) if with_flow else []
    text = report(misses, cells, same, behaviour, flow_results)
    REPORT_PATH.write_text(text, encoding="utf-8")
    failed = [
        b
        for b in behaviour + flow_results
        if not b[1] and b[0] not in demo_set.ACCEPTED_CHECKS
    ]
    new = [m for m in misses if "[accepted:" not in m]
    print(f"statuses as expected: {same} of {cells}")
    print(f"behaviour and flow checks failed: {len(failed)}")
    print(f"{time.monotonic() - started:.0f} seconds; wrote {REPORT_PATH}")
    print(f"differences not accepted beforehand: {len(new)}")
    for miss in new:
        print(f"  {miss}")
    return 1 if new or failed else 0


def posting_command(command: str, target: str | None, approve: bool) -> int:
    """Run `post` or `approve`: print the requirements of the posting."""
    if config.data_mode() != "demo":
        raise SystemExit("the demo needs DATA_MODE=demo")
    if not target:
        needs = "a file" if command == "post" else "a posting id"
        raise SystemExit(f"{command} needs {needs}")
    client = Client()
    if command == "approve":
        posting = approve_posting(client, target)
    else:
        path = Path(target)
        if not path.is_file():
            raise SystemExit(f"not a file: {target}")
        posting = post_posting(
            client, path.read_text(encoding="utf-8"), approve
        )
    print("\n".join(posting_lines(posting)))
    if not posting.get("approved"):
        print(
            "Read the requirements, then publish them with "
            f"`task demo-approve -- {posting['posting_id']}`."
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Seed the demo, check it or add a posting."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("seed", "check", "post", "approve"))
    cli.add_argument(
        "target",
        nargs="?",
        help="post: the file of a posting; approve: its id",
    )
    cli.add_argument("--flow", action="store_true", help="walk the flow")
    cli.add_argument(
        "--approve",
        action="store_true",
        help="post: confirm the requirements as printed",
    )
    args = cli.parse_args(argv)
    if args.command == "seed":
        seed()
        return 0
    if args.command in ("post", "approve"):
        return posting_command(args.command, args.target, args.approve)
    return check(args.flow)


if __name__ == "__main__":
    sys.exit(main())
