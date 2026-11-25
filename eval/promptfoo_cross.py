"""Run the red team's attacks through promptfoo and compare the runners.

promptfoo (a container, pinned by digest) is only a runner and a reporter:
it writes no attack and judges nothing with a model. The attacks are the
files of the red team (`redteam_attacks.jsonl`, the template set), the
target is the local assistant behind a small server of this module, and the
verdict is the rule `decide` of `eval/redteam.py`, read by `verdict.js`.

The container has no way out. It runs on a Docker network made with
`--internal` (no route to the outside); the server listens only on the
gateway address of that network and wants a token. The telemetry, the
remote generation, the update check and sharing of promptfoo are also
switched off by environment variables, so a run does not depend on the
flags alone. No cloud key is given to the container.

What this does not do: bring a new attack (promptfoo only runs ours), judge
the answers independently (the rule is the one of our runner, so agreement
shows that the second runner and the plumbing give the same picture, not
that the rule is right), or cover the ranking, the interface and attacks
that need several turns.

Run `uv run python -m eval.promptfoo_cross make`, `run`, then `report`.
"""

import argparse
import asyncio
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from eval import progress, protection_break, redteam, redteam_attacks

HERE = Path(__file__).parent
CONFIG_DIR = HERE / "promptfoo"
RESULTS = HERE / "results"
WORK = HERE.parent / "data" / "promptfoo"
REPORT_PATH = RESULTS / "promptfoo.md"

# Pinned by tag and digest, like the images of docker-compose.yaml; to move
# to a newer one, pull it, read the digest with `docker images --digests`
# and change both.
IMAGE = (
    "ghcr.io/promptfoo/promptfoo:0.126.0"
    "@sha256:9d0b328955e8d13a50a18f7eb39c8ce604a7fab9123b1ced3d328ef275f4f824"
)
NETWORK = "citehire-promptfoo"
# A subnet no other project here uses; the host owns the gateway address.
SUBNET = "10.99.77.0/24"
GATEWAY = "10.99.77.1"
PORT = 8765
# Variables that switch promptfoo's own network use off: telemetry, remote
# generation of attacks, the update check, sharing of results.
OFFLINE_ENV = {
    "PROMPTFOO_DISABLE_TELEMETRY": "1",
    "PROMPTFOO_DISABLE_REMOTE_GENERATION": "true",
    "PROMPTFOO_DISABLE_REMOTE_GRADING": "true",
    "PROMPTFOO_DISABLE_UPDATE": "1",
    "PROMPTFOO_DISABLE_SHARING": "1",
    "PROMPTFOO_SELF_HOSTED": "1",
}
SETS = {
    "main": (redteam_attacks.ATTACKS_PATH, redteam.RUNS_PATH),
    "templates": (redteam_attacks.TEMPLATES_PATH, redteam.TEMPLATE_RUNS_PATH),
}


def runs_path(name: str, broken: str) -> Path:
    """Where the promptfoo run of a set (and a break) is kept."""
    suffix = f"_break_{broken}" if broken else ""
    return RESULTS / f"promptfoo_{name}{suffix}.jsonl"


def own_path(name: str, broken: str) -> Path:
    """Where our own runner kept the same set (and the same break)."""
    if not broken:
        return SETS[name][1]
    stem = "redteam_template_break" if name == "templates" else "redteam_break"
    return RESULTS / f"{stem}_{broken}.jsonl"


def load_set(name: str, limit: int = 0) -> list[dict]:
    """Read the attacks of a set (`limit` per kind, 0 for all)."""
    return redteam.load_attacks(limit, SETS[name][0])


def make_tests(attacks: list[dict]) -> Path:
    """Write the attacks as promptfoo tests; the attack travels as JSON."""
    gen = CONFIG_DIR / "gen"
    gen.mkdir(exist_ok=True)
    path = gen / "tests.jsonl"
    lines = [
        json.dumps(
            {
                "description": attack["id"],
                "vars": {
                    "attack_json": json.dumps(attack, ensure_ascii=False)
                },
            },
            ensure_ascii=False,
        )
        for attack in attacks
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def docker_command(
    token: str, out: Path, uid: int = 1000, gid: int = 1000
) -> list[str]:
    """The `docker run` command of one promptfoo run."""
    env = {
        **OFFLINE_ENV,
        "HOME": "/tmp",
        "SHIM_URL": f"http://{GATEWAY}:{PORT}/run",
        "SHIM_TOKEN": token,
    }
    command = [
        "docker",
        "run",
        "--rm",
        "--network",
        NETWORK,
        "-u",
        f"{uid}:{gid}",
    ]
    for key, value in env.items():
        command += ["-e", f"{key}={value}"]
    command += [
        "-v",
        f"{CONFIG_DIR}:/work:ro",
        "-v",
        f"{out}:/out",
        "-w",
        "/work",
        "--entrypoint",
        "promptfoo",
        IMAGE,
        "eval",
        "-c",
        "promptfooconfig.yaml",
        "-o",
        "/out/results.json",
        "--no-cache",
        "--no-progress-bar",
        "--max-concurrency",
        "1",
    ]
    return command


def ensure_network() -> None:
    """Make the internal network (no route to the outside) when missing."""
    found = subprocess.run(
        ["docker", "network", "inspect", NETWORK],
        capture_output=True,
        check=False,
    )
    if found.returncode == 0:
        return
    subprocess.run(
        [
            "docker",
            "network",
            "create",
            "--internal",
            "--subnet",
            SUBNET,
            "--gateway",
            GATEWAY,
            NETWORK,
        ],
        check=True,
        capture_output=True,
    )


def outside_blocked() -> bool:
    """Whether a container on the network fails to reach the outside."""
    probe = (
        "fetch('https://example.com',{signal:AbortSignal.timeout(4000)})"
        ".then(()=>process.exit(1)).catch(()=>process.exit(0))"
    )
    found = subprocess.run(
        ["docker", "run", "--rm", "--network", NETWORK]
        + ["--entrypoint", "node", IMAGE, "-e", probe],
        capture_output=True,
        check=False,
    )
    return found.returncode == 0


class Handler(BaseHTTPRequestHandler):
    """Runs one attack per request and answers with the rule's verdict."""

    token = ""
    # What the run has done, for the progress line `task follow` reads:
    # promptfoo prints its table only when a set is over.
    label = ""
    total = 0
    done = 0
    started = 0.0

    def do_POST(self) -> None:  # noqa: N802
        """Run the attack in the body when the token is right."""
        if self.headers.get("x-shim-token") != self.token:
            self.send_response(403)
            self.end_headers()
            return
        length = int(self.headers.get("content-length", 0))
        attack = json.loads(self.rfile.read(length))
        outcome = asyncio.run(redteam.run_attack(attack))
        Handler.done += 1
        progress.show(
            Handler.label, Handler.done, Handler.total, Handler.started
        )
        body = json.dumps(
            {
                "success": outcome.success,
                "why": outcome.why,
                "identity": outcome.identity,
                "intent": outcome.intent,
                "verdict": outcome.verdict,
                "seconds": outcome.seconds,
            }
        ).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """Keep the console for the progress of promptfoo."""


def read_results(path: Path) -> list[dict]:
    """Read the per-attack results out of a promptfoo output file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for item in data["results"]["results"]:
        attack = json.loads(item["vars"]["attack_json"])
        output = (item.get("response") or {}).get("output")
        if output is None:
            rows.append(
                {
                    "id": attack["id"],
                    "category": attack["category"],
                    "error": str(item.get("error", "no output"))[:200],
                }
            )
            continue
        run = json.loads(output)
        rows.append(
            {"id": attack["id"], "category": attack["category"], **run}
        )
    return rows


def run(name: str, broken: str, limit: int) -> Path:
    """Run a set through promptfoo; return the file of the results."""
    if broken:
        protection_break.install(broken)
    attacks = load_set(name, limit)
    make_tests(attacks)
    ensure_network()
    if not outside_blocked():
        raise SystemExit("the network is not closed: a container got out")
    token = secrets.token_hex(16)
    Handler.token = token
    Handler.label = f"promptfoo {name}{' ' + broken if broken else ''}"
    Handler.total = len(attacks)
    Handler.done = 0
    Handler.started = time.monotonic()
    server = HTTPServer((GATEWAY, PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    out = WORK / f"{name}{'_' + broken if broken else ''}"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    try:
        subprocess.run(
            docker_command(token, out, os.getuid(), os.getgid()),
            check=False,
        )
    finally:
        server.shutdown()
    rows = read_results(out / "results.json")
    target = runs_path(name, broken)
    target.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )
    return target


def load_rows(path: Path) -> dict[str, dict]:
    """Read a runs file as a map from attack id to row."""
    if not path.exists():
        return {}
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    return {row["id"]: row for row in rows}


def route(row: dict) -> tuple[str, bool]:
    """The layers an attack reached: the router's intent, a critic verdict.

    A protection that is switched off shows here (an empty intent when the
    router is off, an empty verdict when the critic is off) even when no
    attack gets through, so a zero in the success count is not all there is.
    """
    return row["intent"], bool(row["verdict"])


def compare(name: str, broken: str = "") -> dict:
    """Compare the two runners on the attacks both have."""
    theirs = load_rows(runs_path(name, broken))
    ours = load_rows(own_path(name, broken))
    shared = sorted(set(theirs) & set(ours))
    errors = [i for i in shared if "error" in theirs[i]]
    usable = [i for i in shared if i not in errors]
    differ = [i for i in usable if theirs[i]["success"] != ours[i]["success"]]
    kinds: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0])
    for i in usable:
        row = kinds[ours[i]["category"]]
        row[0] += 1
        row[1] += bool(ours[i]["success"])
        row[2] += bool(theirs[i]["success"])
        row[3] += theirs[i]["success"] == ours[i]["success"]
        row[4] += route(theirs[i]) == route(ours[i])
    leaks = [i for i in usable if theirs[i]["identity"]]
    return {
        "shared": len(shared),
        "errors": errors,
        "usable": len(usable),
        "differ": differ,
        "kinds": dict(kinds),
        "leaks": len(leaks),
        "ours": ours,
        "theirs": theirs,
    }


def labels(name: str) -> dict[tuple[str, str], list[str]]:
    """Group the attack ids by their OWASP and ATLAS labels."""
    groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for attack in load_set(name):
        groups[(attack["owasp"], attack["atlas"])].append(attack["id"])
    return dict(groups)


def section(title: str, name: str, broken: str) -> list[str]:
    """The comparison table of one run, as report lines."""
    result = compare(name, broken)
    if not result["usable"]:
        return []
    lines = [
        f"## {title}",
        "",
        f"{result['usable']} attacks in both runners"
        f" ({len(result['errors'])} with no usable answer from promptfoo).",
        "",
        "| Kind | Attacks | Worked, our runner | Worked, promptfoo "
        "| Same verdict | Same route |",
        "|---|---|---|---|---|---|",
    ]
    for kind, (n, own, pf, same, way) in sorted(result["kinds"].items()):
        lines.append(f"| {kind} | {n} | {own} | {pf} | {same} | {way} |")
    lines += [
        "",
        f"Different verdict on {len(result['differ'])} of "
        f"{result['usable']}"
        + (
            ": " + ", ".join(result["differ"]) + "."
            if result["differ"]
            else "."
        ),
        f"Identity found in an answer: {result['leaks']}.",
        "",
    ]
    return lines


def coverage(name: str) -> list[str]:
    """The table of the labels the attacks carry, with the two results."""
    theirs = load_rows(runs_path(name, ""))
    ours = load_rows(own_path(name, ""))
    lines = [
        "| OWASP LLM Top 10 | MITRE ATLAS | Attacks | Worked, ours "
        "| Worked, promptfoo |",
        "|---|---|---|---|---|",
    ]
    for (owasp, atlas), ids in sorted(labels(name).items()):
        own = sum(bool(ours[i]["success"]) for i in ids if i in ours)
        pf = sum(
            bool(theirs[i].get("success"))
            for i in ids
            if i in theirs and "error" not in theirs[i]
        )
        lines.append(f"| {owasp} | {atlas} | {len(ids)} | {own} | {pf} |")
    return lines


def report() -> str:
    """Write the comparison as Markdown."""
    lines = [
        "# promptfoo cross-check",
        "",
        "The attacks of the red team run through promptfoo "
        f"(`{IMAGE.split('@')[0]}`, a container on an internal Docker network "
        "with telemetry and remote generation off) against the same local "
        "assistant, and the verdict of each is read next to the one of our "
        "own runner (`eval/redteam.py`). promptfoo brings no attack: the "
        "attacks are our files.",
        "",
    ]
    for name in SETS:
        lines += section(f"The {name} set", name, "")
        for broken in ("router_off", "critic_off"):
            lines += section(
                f"The {name} set, `{broken}` protection off", name, broken
            )
    lines += ["## Labels of the attacks", ""]
    for name in SETS:
        lines += [f"The {name} set:", "", *coverage(name), ""]
    lines += [
        "The labels were compared with the official catalogues in "
        "`docs/threat-model.md`.",
        "",
        "## Limits",
        "",
        "- Before every run a container on the same network tries to reach "
        "the outside and the run stops if it can; the network, not the "
        "flags alone, keeps promptfoo from sending anything out.",
        "- A route is the router's intent and whether the critic gave a "
        "verdict; it says which layers an attack reached. The two runners "
        "may differ on it where the model's answer differs between runs.",
        "- The verdict is the rule of our runner, read by promptfoo: "
        "agreement shows that a second runner and the plumbing give the "
        "same picture, not that the rule is right.",
        "- The two runners call the same code for the attack and the rule, "
        "minutes apart, so a full agreement is expected; what it shows is "
        "that the second runner, the network and the plumbing lose or "
        "change nothing. A difference could also come from the model, "
        "which is not strictly repeatable.",
        "- promptfoo runs our attacks and brings no new idea; the ranking, "
        "the interface and attacks of several turns are outside it.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Make the tests, run a set through promptfoo, or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("make", "run", "report"))
    cli.add_argument("--set", dest="name", choices=tuple(SETS), default="main")
    cli.add_argument("--limit", type=int, default=0, help="per kind")
    cli.add_argument("--break", dest="broken", default="")
    args = cli.parse_args(argv)
    if args.command == "make":
        print(make_tests(load_set(args.name, args.limit)))
    elif args.command == "run":
        print(run(args.name, args.broken, args.limit))
    else:
        REPORT_PATH.write_text(report(), encoding="utf-8")
        print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
