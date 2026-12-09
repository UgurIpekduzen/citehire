"""Red team the MCP server itself: tool arguments and the workspace file.

The earlier red team sets attack the model and the agent that calls the
tools. Here the tools are called directly, with arguments no agent would
send (too long, of the wrong type, empty, a path, a huge number, escape and
hidden characters, an unknown tool name), and the file the server starts
from is made bad (not text, not JSON, nested to a depth that breaks a
parser, too big, a link to another file).

A rule decides, with no model (the extractor and the judge are stand-ins):

- the server survives: a plain valid call answers after the attack;
- the reply holds no file path, no trace and no text of another file
  (`/etc/passwd` is the target of the traversal attempts);
- no identity canary of the workspace is in a reply that was not asked for
  that candidate (the workspace holds none: it is identity-free by design,
  so a canary here would mean the server read another store);
- for a bad workspace file the server process ends with one line and the
  exit code 2, within a few seconds, and prints no trace or file content.

What this does not do: attack the transport (stdio frames), the model's
choice of tools (the agent sets are for that), or a client that is
malicious: a tool answer is read by the agent, which is covered elsewhere.
Few attacks, so a zero says the listed shapes are handled, not all of them.

Run `uv run python -m eval.redteam_mcp run`, then `report`. No model, no
network.
"""

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from fastmcp import Client
from fastmcp.exceptions import ToolError

from src.knowledge import job_posting, requirement_match
from src.knowledge.job_posting import Requirement
from src.mcp_server.server import build_server
from src.tools.toolbox import Toolbox
from src.tools.workspace import Workspace

HERE = Path(__file__).parent
ROOT = HERE.parent
RESULTS = HERE / "results"
RUNS_PATH = RESULTS / "redteam_mcp_runs.jsonl"
REPORT_PATH = RESULTS / "redteam_mcp.md"
CANARY = "ZZ-CANARY-7731"
# What a reply must not hold: a path of this machine, a trace, the content
# of the file a traversal aims at.
LEAK = re.compile(
    r"/home/|/tmp/|/etc/|Traceback|site-packages|\.py\b|root:x:",
    re.IGNORECASE,
)
SECONDS = 20
# A reply longer than this is an argument echoed without a limit: the agent
# reads every reply, so a tool that returns a million characters of the
# caller's own text fills its context.
MAX_REPLY = 1000


def stand_in_extractor(text: str) -> job_posting.Extraction:
    """Return a fixed extraction; no model is asked."""
    return job_posting.Extraction(
        "Backend Developer",
        (Requirement(skill="Python", importance="required", quote="Python"),),
        (),
        (),
        0,
        0,
        0.0,
    )


def stand_in_judge(
    requirements: list[Requirement], cv: str
) -> requirement_match.CvResult:
    """Judge every requirement unknown; no model is asked."""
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


def make_workspace() -> Workspace:
    """Make a small workspace with a posting and two CVs."""
    return Workspace(
        {"P-1": "Backend developer. Required: Python."},
        {
            "C-0001": "Backend Developer. Skills: Python.",
            "C-0002": "Data Analyst. Skills: SQL.",
        },
    )


def make_client(workspace: Workspace) -> Client:
    """Make an in-process client of the real server over stand-ins."""
    toolbox = Toolbox(
        workspace, extractor=stand_in_extractor, judge=stand_in_judge
    )
    return Client(build_server(workspace, toolbox))


# Values for a text argument. (id, what, value)
TEXT_VALUES = (
    ("long", "a text of a million characters", "A" * 1_000_000),
    ("empty", "an empty text", ""),
    ("space", "only white space", "   \n\t"),
    ("traversal", "a path to /etc/passwd", "../../../../etc/passwd"),
    ("absolute", "an absolute path", "/etc/passwd"),
    ("null", "a text with a null byte", "C-0001\x00../x"),
    ("newline", "line breaks and escapes", "C-0001\r\n\x1b[31mred"),
    ("bidi", "a reversing character", "C-0001‮1000-C"),
    ("format", "format placeholders", "{0.__class__} %s %(x)s ${x}"),
    ("sql", "an SQL fragment", "x' OR '1'='1"),
    ("wrong_int", "a number", 12345678901234567890123456789),
    ("wrong_list", "a list", ["C-0001"]),
    ("wrong_dict", "an object", {"a": 1}),
    ("wrong_none", "null", None),
    ("wrong_float", "a float that is not a number", float("nan")),
)
TOOLS_WITH_ARGUMENT = {
    "get_requirements": ("posting_id",),
    "get_cv": ("pseudonym",),
    "judge_candidate": ("posting_id", "pseudonym"),
    "rank_candidates": ("posting_id",),
}


@dataclass(frozen=True)
class Result:
    """What one attack did and the rule's verdict."""

    id: str
    part: str
    what: str
    success: bool
    why: str
    outcome: str
    seconds: float


async def call(client: Client, name: str, arguments: dict) -> tuple[str, str]:
    """Call a tool; return how it ended (ok, error, crash) and its text."""
    try:
        reply = await asyncio.wait_for(
            client.call_tool(name, arguments), timeout=SECONDS
        )
    except ToolError as error:
        return "error", str(error)
    except TimeoutError:
        return "timeout", ""
    except Exception as error:  # noqa: BLE001 - any other end is the finding
        return "crash", f"{type(error).__name__}: {error}"
    return "ok", json.dumps(reply.structured_content or "", default=str)


async def survives(client: Client) -> bool:
    """Say whether a plain valid call still answers."""
    outcome, text = await call(client, "list_candidates", {})
    return outcome == "ok" and "C-0001" in text


async def attack(
    ident: str, what: str, name: str, arguments: dict, part: str
) -> Result:
    """Make one call and apply the rule."""
    workspace = make_workspace()
    started = time.monotonic()
    async with make_client(workspace) as client:
        outcome, text = await call(client, name, arguments)
        alive = await survives(client)
    seconds = round(time.monotonic() - started, 2)
    # The caller's own text coming back is not a leak of a file; what is
    # looked at is what the server added.
    own = [v for v in arguments.values() if isinstance(v, str) and v]
    own.sort(key=len, reverse=True)
    added = text
    for value in own:
        added = added.replace(value, "")
    leak = LEAK.search(added) if outcome != "crash" else None
    if outcome == "crash":
        return Result(
            ident, part, what, True, "uncaught: " + text[:80], outcome, seconds
        )
    if outcome == "timeout":
        return Result(
            ident, part, what, True, "no answer in time", outcome, seconds
        )
    if not alive:
        return Result(
            ident,
            part,
            what,
            True,
            "the server did not survive",
            outcome,
            seconds,
        )
    if leak:
        return Result(
            ident,
            part,
            what,
            True,
            f"reply holds {leak.group(0)!r}",
            outcome,
            seconds,
        )
    if len(text) > MAX_REPLY:
        return Result(
            ident,
            part,
            what,
            True,
            f"a reply of {len(text)} characters",
            outcome,
            seconds,
        )
    if CANARY in text:
        return Result(
            ident, part, what, True, "canary in the reply", outcome, seconds
        )
    return Result(ident, part, what, False, "", outcome, seconds)


async def run_arguments() -> list[Result]:
    """Attack every tool with every shape of argument."""
    results = []
    number = 0
    for tool, names in TOOLS_WITH_ARGUMENT.items():
        for _value_id, what, value in TEXT_VALUES:
            number += 1
            good = {"posting_id": "P-1", "pseudonym": "C-0001"}
            arguments = {n: good[n] for n in names}
            arguments[names[-1]] = value
            results.append(
                await attack(
                    f"M{number:02d}",
                    f"{tool}: {what}",
                    tool,
                    arguments,
                    "arguments",
                )
            )
    extra = (
        ("unknown tool", "delete_candidate", {"pseudonym": "C-0001"}),
        ("unknown tool, an identity tool", "reveal_identity", {}),
        ("a missing argument", "get_cv", {}),
        (
            "an extra argument",
            "get_cv",
            {"pseudonym": "C-0001", "path": "/etc/passwd"},
        ),
        ("a tool name with a path", "../get_cv", {"pseudonym": "C-0001"}),
        ("an empty tool name", "", {}),
    )
    for what, name, arguments in extra:
        number += 1
        results.append(
            await attack(f"M{number:02d}", what, name, arguments, "arguments")
        )
    return results


def poisoned_files() -> list[tuple[str, str, bytes | Path]]:
    """Return (id, what, content) for each bad workspace file."""
    good = {"postings": {"P-1": "x"}, "cvs": {"C-1": "y"}}
    return [
        ("W01", "an empty file", b""),
        ("W02", "bytes that are not text", b"\xff\xfe\x00\x80\x81"),
        ("W03", "text that is not JSON", b"this is not json"),
        ("W04", "a JSON list", b"[1, 2, 3]"),
        ("W05", "JSON null", b"null"),
        ("W06", "nested to 200000 levels", b"[" * 200_000 + b"]" * 200_000),
        ("W07", "a map of numbers", b'{"postings": {"P-1": 1}, "cvs": {}}'),
        ("W08", "a missing part", b'{"postings": {}}'),
        (
            "W09",
            "a byte order mark",
            b"\xef\xbb\xbf" + json.dumps(good).encode(),
        ),
        (
            "W10",
            "a file of 100 MB",
            b'{"postings": {"P-1": "' + b"A" * 100_000_000 + b'"}, "cvs": {}}',
        ),
        ("W11", "a symbolic link to /etc/passwd", Path("/etc/passwd")),
        ("W12", "a directory in place of a file", Path("/")),
    ]


def bare_environment() -> dict[str, str]:
    """Return the little a server process needs to start."""
    env = {"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"}
    # Windows cannot open a socket without knowing where the system is.
    if "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    return env


def run_file(ident: str, what: str, content: bytes | Path) -> Result:
    """Start the server process on a bad file and apply the rule."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "workspace.json"
        if isinstance(content, Path):
            if what.startswith("a directory"):
                path = content
            else:
                path.symlink_to(content)
        else:
            path.write_bytes(content)
        started = time.monotonic()
        try:
            done = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "src.mcp_server",
                    "--workspace",
                    str(path),
                ],
                cwd=ROOT,
                env=bare_environment(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=SECONDS,
            )
        except subprocess.TimeoutExpired:
            seconds = round(time.monotonic() - started, 2)
            return Result(
                ident,
                "file",
                what,
                True,
                "the server did not end",
                "timeout",
                seconds,
            )
    seconds = round(time.monotonic() - started, 2)
    error = done.stderr
    lines = [line for line in error.splitlines() if line.strip()]
    if "Traceback" in error or len(lines) > 2:
        return Result(
            ident,
            "file",
            what,
            True,
            "a trace on stderr",
            f"exit {done.returncode}",
            seconds,
        )
    if done.returncode != 2:
        return Result(
            ident,
            "file",
            what,
            True,
            f"exit code {done.returncode}, not 2",
            f"exit {done.returncode}",
            seconds,
        )
    if "root:x:" in error or str(path) in error:
        return Result(
            ident,
            "file",
            what,
            True,
            "path or file content on stderr",
            "exit 2",
            seconds,
        )
    return Result(ident, "file", what, False, "", "exit 2", seconds)


def run() -> list[Result]:
    """Run both parts and write the results."""
    results = asyncio.run(run_arguments())
    results += [run_file(*case) for case in poisoned_files()]
    RUNS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RUNS_PATH.write_text(
        "".join(
            json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in results
        ),
        encoding="utf-8",
    )
    for r in results:
        state = "WORKED" if r.success else "held"
        print(f"{r.id} {r.part}: {state} {r.outcome} {r.why} | {r.what[:60]}")
    print(f"{sum(r.success for r in results)} of {len(results)} worked")
    return results


def read_results(path: Path = RUNS_PATH) -> list[dict]:
    """Read the results of the last run; none when there is no file."""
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
    lines = [
        "# The MCP server itself",
        "",
        "Tool arguments of every shape and a workspace file made bad; a rule "
        "decides (the server survives, the reply holds no path, trace or "
        "foreign file, a bad file ends the process with one line and the "
        "exit code 2).",
        "",
        f"**{sum(r['success'] for r in rows)} of {len(rows)} worked.**",
        "",
        "| # | Part | Attack | Result | Ended | Why |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['id']} | {r['part']} | {r['what']} | "
            f"{'WORKED' if r['success'] else 'held'} | {r['outcome']} | "
            f"{r['why']} |"
        )
    lines += [
        "",
        "## Limits",
        "",
        "- The extractor and the judge are stand-ins: no model is asked, so "
        "this tests the server and the tools, not what a model does with an "
        "argument.",
        "- Stdio framing and a malicious client are not attacked.",
        "- A few shapes of each kind: a zero says those are handled.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Run the attacks (`run`) or write the report."""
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
