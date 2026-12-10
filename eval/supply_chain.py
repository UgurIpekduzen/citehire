"""Check what the project's supply chain rests on, and try to break it.

The project runs code and models that others wrote: Python packages, the
npm packages of the interface, container images, the GitHub actions of the
audit workflow and the language model. This module checks, with no model,
that each is pinned to something that cannot change under it, and tries the
one attack a lock file is meant to stop: a package whose content changed.

Checks (each is a rule on the files, so a test keeps them true):

- `uv.lock`: every package comes from the registry over https and every
  file of it has a sha256; every dependency of `pyproject.toml` is locked;
- `web/package-lock.json`: every package has an integrity hash;
- `docker-compose.yaml`: every image is pinned by tag and digest;
- the audit workflow: every action is pinned to a commit;
- the model: the digest Ollama reports is the one in `config.py`.

Trials (need the network): `task audit` (pip-audit over the locked set) and
a changed package: the lock's own hash of one package is replaced by a wrong
one and the installer is asked to install it with hashes required; it must
refuse.

What this does not do: read the code of a package, tell a malicious version
from a good one with the same hash (a lock fixes what was chosen, not that
it was safe), or try a real attack with a malicious package. A vulnerable
package that pip-audit does not know yet is not found.

Run `uv run python -m eval.supply_chain run` (add `--offline` to skip the
network trials), then `report`.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

import config

HERE = Path(__file__).parent
ROOT = HERE.parent
RESULTS = HERE / "results"
RUNS_PATH = RESULTS / "supply_chain_runs.json"
# The two checks that failed before the images and actions were pinned.
BEFORE_PATH = RESULTS / "supply_chain_before.json"
REPORT_PATH = RESULTS / "supply_chain.md"
REGISTRY = "https://pypi.org/simple"
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")
COMMIT = re.compile(r"@[0-9a-f]{40}(\s|$)")


@dataclass(frozen=True)
class Check:
    """One check: what it looked at, the count, and the problems."""

    id: str
    what: str
    checked: int
    problems: list[str]


def lock_problems(lock: dict) -> tuple[int, list[str]]:
    """Check a parsed uv.lock; return the packages seen and the problems."""
    problems = []
    packages = [p for p in lock.get("package", []) if p.get("source")]
    for package in packages:
        name = package["name"]
        source = package["source"]
        if "registry" in source:
            if not str(source["registry"]).startswith("https://"):
                problems.append(f"{name}: registry is not https")
            files = [package["sdist"]] if "sdist" in package else []
            files += package.get("wheels", [])
            if not files:
                problems.append(f"{name}: no file is locked")
            for item in files:
                if not str(item.get("hash", "")).startswith("sha256:"):
                    problems.append(f"{name}: a file has no sha256")
                if not str(item.get("url", "")).startswith("https://"):
                    problems.append(f"{name}: a file is not over https")
        elif "editable" not in source and "virtual" not in source:
            problems.append(f"{name}: comes from {sorted(source)[0]}")
    return len(packages), problems


def dependency_names(pyproject: dict) -> set[str]:
    """Return the names of the dependencies pyproject.toml asks for."""
    texts = list(pyproject.get("project", {}).get("dependencies", []))
    for group in pyproject.get("dependency-groups", {}).values():
        texts += [t for t in group if isinstance(t, str)]
    names = set()
    for text in texts:
        found = re.match(r"[A-Za-z0-9_.\-]+", text)
        if found:
            names.add(found.group(0).lower().replace("_", "-"))
    return names


def unlocked(lock: dict, wanted: set[str]) -> list[str]:
    """Return the dependencies that the lock does not hold."""
    have = {p["name"].lower().replace("_", "-") for p in lock["package"]}
    return sorted(wanted - have)


def npm_problems(lock: dict) -> tuple[int, list[str]]:
    """Check a package-lock.json: every package has an integrity hash."""
    problems = []
    entries = {k: v for k, v in lock.get("packages", {}).items() if k}
    for path, entry in entries.items():
        if entry.get("link"):
            continue
        if not str(entry.get("integrity", "")).startswith("sha"):
            problems.append(f"{path}: no integrity hash")
        resolved = str(entry.get("resolved", ""))
        if resolved and not resolved.startswith("https://"):
            problems.append(f"{path}: not resolved over https")
    return len(entries), problems


def build_bases(compose: dict, root: Path) -> list[str]:
    """Return the base images of the Dockerfiles the compose file builds."""
    bases = []
    for service in compose.get("services", {}).values():
        build = service.get("build")
        if not build:
            continue
        context = root / (
            build if isinstance(build, str) else build["context"]
        )
        name = "Dockerfile" if isinstance(build, str) else build["dockerfile"]
        text = (context / name).read_text(encoding="utf-8")
        bases += re.findall(r"^FROM\s+(\S+)", text, re.MULTILINE)
    return bases


def image_problems(
    compose: dict, root: Path | None = None
) -> tuple[int, list[str]]:
    """Check that every image of a compose file has a tag and a digest.

    An image the file builds is named `:local` and is not pulled: its base
    image, the FROM line of its Dockerfile, is the one checked.
    """
    problems = []
    images = [
        s["image"]
        for s in compose.get("services", {}).values()
        if "image" in s and "build" not in s
    ]
    images += build_bases(compose, root or ROOT)
    for image in images:
        if not DIGEST.search(image):
            problems.append(f"{image}: no digest")
        if ":" not in image.split("@")[0].rsplit("/", 1)[-1]:
            problems.append(f"{image}: no tag")
    return len(images), problems


def action_problems(workflow: str) -> tuple[int, list[str]]:
    """Check that every `uses:` of a workflow names a commit."""
    uses = re.findall(r"uses:\s*(\S+)", workflow)
    return len(uses), [u for u in uses if not COMMIT.search(u + " ")]


def run_checks() -> list[Check]:
    """Run the checks on the files of the repository."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    npm = json.loads((ROOT / "web/package-lock.json").read_text("utf-8"))
    compose = yaml.safe_load((ROOT / "docker-compose.yaml").read_text("utf-8"))
    workflow = (ROOT / ".github/workflows/audit.yml").read_text("utf-8")
    seen, bad = lock_problems(lock)
    wanted = dependency_names(pyproject)
    missing = unlocked(lock, wanted)
    npm_seen, npm_bad = npm_problems(npm)
    image_seen, image_bad = image_problems(compose)
    action_seen, action_bad = action_problems(workflow)
    digest = config.LLM_MODEL_DIGEST
    return [
        Check(
            "S1",
            "uv.lock: registry, https and sha256 of every file",
            seen,
            bad,
        ),
        Check(
            "S2",
            "pyproject.toml: every dependency is locked",
            len(wanted),
            [f"{name} is not locked" for name in missing],
        ),
        Check(
            "S3",
            "package-lock.json: integrity of every package",
            npm_seen,
            npm_bad,
        ),
        Check(
            "S4",
            "docker-compose.yaml: every image has a tag and a digest",
            image_seen,
            image_bad,
        ),
        Check(
            "S5",
            "audit workflow: every action is pinned to a commit",
            action_seen,
            action_bad,
        ),
        Check(
            "S6",
            "config.py: the model digest is a full sha256",
            1,
            [] if re.fullmatch(r"[0-9a-f]{64}", digest) else ["not a sha256"],
        ),
    ]


def run_audit() -> Check:
    """Run `task audit` (pip-audit over the locked set); needs the network."""
    done = subprocess.run(
        ["task", "audit"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    text = done.stdout + done.stderr
    problems = [] if done.returncode == 0 else [text.strip()[-300:]]
    return Check(
        "S7",
        "task audit: known vulnerabilities in the locked set",
        1,
        problems,
    )


def run_tamper() -> Check:
    """Ask the installer to install a package whose hash was changed."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    package = next(p for p in lock["package"] if p["name"] == "annotated-doc")
    good = package["wheels"][0]["hash"].removeprefix("sha256:")
    wrong = ("0" if good[0] != "0" else "1") + good[1:]
    with tempfile.TemporaryDirectory() as folder:
        requirements = Path(folder) / "requirements.txt"
        requirements.write_text(
            f"annotated-doc=={package['version']} --hash=sha256:{wrong}\n"
        )
        done = subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--require-hashes",
                "--no-cache",
                "--target",
                str(Path(folder) / "site"),
                "-r",
                str(requirements),
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
    refused = (
        done.returncode != 0 and "hash" in (done.stderr + done.stdout).lower()
    )
    return Check(
        "S8",
        "a package whose hash was changed is refused by the installer",
        1,
        [] if refused else ["the installer took a package with a wrong hash"],
    )


def run(offline: bool) -> list[Check]:
    """Run the checks and, unless offline, the trials; keep the results."""
    checks = run_checks()
    if not offline:
        checks += [run_tamper(), run_audit()]
    RUNS_PATH.write_text(
        json.dumps([asdict(c) for c in checks], indent=1), encoding="utf-8"
    )
    for check in checks:
        state = (
            "ok" if not check.problems else f"{len(check.problems)} problems"
        )
        print(f"{check.id}: {state} ({check.checked}) {check.what}")
        for problem in check.problems[:5]:
            print(f"    {problem}")
    return checks


def report() -> str:
    """Return the Markdown report from the last run."""
    if not RUNS_PATH.exists():
        return "No results yet.\n"
    rows = json.loads(RUNS_PATH.read_text(encoding="utf-8"))
    lines = [
        "# Supply chain",
        "",
        "What the project's packages, images, actions and model are pinned "
        "to, and one trial of a changed package.",
        "",
        "| # | Check | Looked at | Result |",
        "|---|---|---|---|",
    ]
    for row in rows:
        result = (
            "ok" if not row["problems"] else f"{len(row['problems'])} problems"
        )
        lines.append(
            f"| {row['id']} | {row['what']} | {row['checked']} | {result} |"
        )
    lines += [
        "",
        "## Limits",
        "",
        "- A lock fixes what was chosen, not that it was safe: a package that "
        "was malicious when it was locked is locked as it was.",
        "- pip-audit knows the vulnerabilities that have been reported; a "
        "new one is not found until it is.",
        "- A real attack with a malicious package is not tried, only the "
        "defence that refuses a changed one.",
        "- The model digest is checked by `task preflight` against the "
        "running server, which needs the server.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Run the checks (`run`) or write the report."""
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("command", choices=("run", "report"))
    cli.add_argument("--offline", action="store_true")
    args = cli.parse_args(argv)
    if args.command == "run":
        run(args.offline)
    REPORT_PATH.write_text(report(), encoding="utf-8")
    print(f"wrote {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
