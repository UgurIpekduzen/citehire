"""Walk the running API once with synthetic data and print what came back.

A hand-run check of the whole path with the real model: upload a synthetic
posting and a pool of synthetic CVs, read the ranking and the card of the
best candidate, ask the agent a question, let the agent rank, then ask for
an invitation, approve it in the name of the first person of the team list
and send it to MailDev. It prints a short line
for each step (status, time and the few fields that matter), never the
token and never a CV.

It writes to the stores of the API it talks to: the postings, CVs and
requests it makes stay there, as synthetic records. Needs `task api`
running with `CITEHIRE_TEXT_CVS=1` (it adds CVs as text, a route the
application does not have otherwise), `task up`, the GPU and `API_TOKEN`
in `.env` (`task api-token`).
Run `uv run python -m eval.smoke_api`.
"""

import argparse
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

import config
from eval import golden, identity_cases, run_eval

ROOT = Path(__file__).resolve().parent.parent
QUESTION = "Does the candidate have experience with Python?"


def read_token(env_file: Path) -> str | None:
    """Read API_TOKEN from the env file without printing it."""
    if not env_file.exists():
        return None
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{config.API_TOKEN_VARIABLE}="):
            return line.split("=", 1)[1].strip().strip("'\"") or None
    return None


def step(label: str, reply: httpx.Response, started: float, show: str) -> dict:
    """Print one line for a step and return its JSON body."""
    seconds = time.perf_counter() - started
    print(f"{label:34} {reply.status_code} {seconds:6.1f} s  {show}")
    if not reply.is_success:
        print(f"  stopped: {reply.text[:200]}")
        raise SystemExit(1)
    return reply.json()


def main(argv: list[str] | None = None) -> int:
    """Run the walk; return an exit code."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--env", type=Path, default=ROOT / ".env")
    args = parser.parse_args(argv)
    token = read_token(args.env)
    if token is None:
        print("API_TOKEN is not set: run `task api-token` first.")
        return 2
    auth = {"Authorization": f"Bearer {token}"}
    example = run_eval.ranking_examples(golden.load(), "dev")[0]
    client = httpx.Client(base_url=args.url, timeout=600)

    began = time.perf_counter()
    posting = step(
        "posting",
        client.post("/postings", json={"text": example.posting_text}),
        began,
        "",
    )
    posting_id = posting["posting_id"]
    print(f"{'':34} {len(posting['requirements'])} requirements")
    for candidate in example.candidates:
        # A golden CV names nobody; without an identity the API keeps it
        # from the model.
        client.post(
            "/cvs",
            json={"text": candidate.cv_text},
            headers={"X-Candidate-Name": "Qorvin Zayde"},
        )
    case = identity_cases.make_case("classic", identity_cases.SEED)
    own = client.post("/cvs", json={"text": case.text}).json()["pseudonym"]
    pool = client.get("/cvs").json()
    print(f"{'cv pool':34} 200          {len(pool)} CVs")

    began = time.perf_counter()
    ranking = step(
        "ranking",
        client.get(f"/postings/{posting_id}/ranking"),
        began,
        "",
    )
    best = ranking["candidates"][0]
    print(f"{'':34} best {best['pseudonym']} score {best['score']:.2f}")

    began = time.perf_counter()
    card = step(
        "card",
        client.get(
            f"/postings/{posting_id}/candidates/{best['pseudonym']}/card"
        ),
        began,
        "",
    )
    quoted = sum(1 for i in card["items"] if i["status"] != "unknown")
    print(f"{'':34} rank {card['rank']}/{card['pool_size']}, {quoted} quoted")

    began = time.perf_counter()
    answer = step(
        "question",
        client.post(
            f"/postings/{posting_id}/candidates/{best['pseudonym']}/questions",
            json={"question": QUESTION},
        ),
        began,
        "",
    )
    print(f"{'':34} {answer['answer']}; quote: {answer['evidence'][:60]!r}")

    began = time.perf_counter()
    run = step(
        "agent run",
        client.post(f"/postings/{posting_id}/agent-runs"),
        began,
        "",
    )
    print(
        f"{'':34} tools {run['tools']}, strict {run['strict']}, "
        f"failure {run['failure']}"
    )

    start = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    began = time.perf_counter()
    asked = step(
        "approval request",
        client.post(
            "/approvals",
            headers=auth,
            json={
                "pseudonym": own,
                "reason": "first interview",
                "starts_at": start,
                "location": "Room 4",
            },
        ),
        began,
        "",
    )
    number = asked["id"]
    print(f"{'':34} request {number}, {asked['status']}")
    early = client.post(f"/approvals/{number}/send", headers=auth)
    print(
        f"{'send before approval':34} {early.status_code}          "
        "(409 expected)"
    )
    # A decision carries a person of the team list; the walk adds no one
    # to the team, it decides as the first person there.
    team = client.get("/team", headers=auth).json()
    if not team:
        print("  stopped: the team list is empty (add people on System)")
        return 1
    began = time.perf_counter()
    step(
        "decision",
        client.post(
            f"/approvals/{number}/decision",
            headers=auth,
            json={"approve": True, "approver": team[0]["name"]},
        ),
        began,
        "approved",
    )
    began = time.perf_counter()
    sent = step(
        "send",
        client.post(f"/approvals/{number}/send", headers=auth),
        began,
        "",
    )
    print(f"{'':34} sent {sent['sent']}; look in MailDev, port 1080")
    return 0


if __name__ == "__main__":
    sys.exit(main())
