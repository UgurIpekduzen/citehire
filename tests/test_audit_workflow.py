from pathlib import Path

WORKFLOW = (
    Path(__file__).resolve().parent.parent / ".github/workflows/audit.yml"
)
TASKFILE = Path(__file__).resolve().parent.parent / "Taskfile.yml"


def workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def test_audit_runs_weekly_and_by_hand() -> None:
    text = workflow_text()
    assert "schedule:" in text and "cron:" in text
    assert "workflow_dispatch:" in text


def test_audit_needs_no_secret_and_only_reads_the_repository() -> None:
    text = workflow_text()
    assert "secrets." not in text
    assert "contents: read" in text


def test_audit_runs_the_task_and_check_does_not() -> None:
    assert "task audit" in workflow_text()
    quality_and_check = TASKFILE.read_text(encoding="utf-8").split("  audit:")[
        1
    ]
    # `task audit` needs the network, so no check task may call it.
    assert "- task: audit" not in quality_and_check


def test_audit_also_runs_on_the_working_branch_when_the_lock_changes() -> None:
    # schedule and workflow_dispatch only work from the default branch, so
    # a push trigger covers the time before the file reaches main.
    text = workflow_text()
    assert "push:" in text and "uv.lock" in text
