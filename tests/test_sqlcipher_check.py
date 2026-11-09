from pathlib import Path

from eval.experiments.sqlcipher_check import run_checks


def test_sqlcipher_keeps_identity_off_disk(tmp_path: Path) -> None:
    checks, _ = run_checks(tmp_path)
    failed = [check.name for check in checks if not check.ok]
    assert not failed, f"failed checks: {failed}"
