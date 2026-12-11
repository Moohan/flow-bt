"""Offline tests for the role-routed Cline supervisor."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from orchestration.run import Supervisor
from orchestration.session import command, read_result, terminate_tree, validate_plan
from orchestration.workspace import Halt, check_scope, git, snapshot


def test_command_routes_roles_without_credentials() -> None:
    args = command("cline", "reviewer", 120)
    assert args == [
        "cline", "--act", "--auto-approve", "true",
        "--provider", "openai-compatible", "--model", "agent-reviewer",
        "--timeout", "120", "--json",
    ]
    assert "--yolo" not in args and "--zen" not in args


def test_plan_cannot_escalate_hardware_or_repeat_task() -> None:
    plan = {
        "status": "ready", "task_id": "Q5", "role": "researcher",
        "hardware": "known-sequence", "acceptance": ["Capture actual DATA bytes"],
    }
    validate_plan(plan, "known-sequence", set())
    with pytest.raises(Halt, match="permission"):
        validate_plan(plan, "none", set())
    with pytest.raises(Halt, match="already attempted"):
        validate_plan(plan, "known-sequence", {"Q5"})
    with pytest.raises(Halt, match="Coder"):
        validate_plan({**plan, "role": "coder"}, "known-sequence", set())


def test_result_requires_valid_status_and_summary(tmp_path: Path) -> None:
    result = tmp_path / "result.json"
    with pytest.raises(Halt, match="Missing"):
        read_result(result, ("pass",))
    result.write_text(json.dumps({"status": "pass"}), encoding="utf-8")
    with pytest.raises(Halt, match="summary"):
        read_result(result, ("pass",))
    result.write_text(
        json.dumps({"status": "pass", "summary": "Reviewed"}), encoding="utf-8",
    )
    assert read_result(result, ("pass",))["summary"] == "Reviewed"


def test_scope_preserves_existing_fixtures_and_role_boundaries() -> None:
    check_scope("researcher", {"research/probe.py", "tests/fixtures/new.hex"}, set())
    with pytest.raises(Halt, match="Out-of-scope"):
        check_scope("researcher", {"src/flow_bt/client.py"}, set())
    with pytest.raises(Halt, match="Existing"):
        check_scope("coder", {"tests/fixtures/old.hex"}, {"tests/fixtures/old.hex"})
    with pytest.raises(Halt, match="Out-of-scope"):
        check_scope("coder", {"orchestration/run.py"}, set())


def init_repo(root: Path) -> Path:
    git(root, "init", "-b", "local-test")
    git(root, "config", "user.name", "Harness tests")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "commit.gpgsign", "false")
    (root / ".gitignore").write_text(".harness/\n", encoding="utf-8")
    (root / "docs").mkdir()
    (root / "docs/TASKS.md").write_text("Q2: open\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-m", "base")
    state = root / ".harness" / "test"
    state.mkdir(parents=True)
    return state


def test_snapshot_stable_after_staging_new_file(tmp_path: Path) -> None:
    init_repo(tmp_path)
    (tmp_path / "new.py").write_text("pass\n", encoding="utf-8")
    before = snapshot(tmp_path)
    git(tmp_path, "add", "new.py")
    after = snapshot(tmp_path)
    assert before.changed == after.changed == {"new.py"}
    assert before.fingerprint == after.fingerprint
    assert after.staged == {"new.py"}


def test_cycle_commits_reviewed_new_file(tmp_path: Path) -> None:
    state = init_repo(tmp_path)
    supervisor = Supervisor(tmp_path, "cline", state, 120, "none", True)
    calls: list[str] = []

    def session(role: str, mission: str, statuses: tuple[str, ...],
                **options: object) -> dict[str, object]:
        calls.append(role)
        if "ready" in statuses:
            return {"status": "ready", "summary": "Add a tool",
                    "task_id": "Q2", "role": "coder", "hardware": "none",
                    "acceptance": ["Create file"]}
        if role == "coder":
            (tmp_path / "research").mkdir()
            (tmp_path / "research/tool.py").write_text("pass\n", encoding="utf-8")
            return {"status": "done", "summary": "Added tool"}
        if role == "reviewer":
            return {"status": "pass", "summary": "Reviewed tool"}
        (tmp_path / "docs/TASKS.md").write_text("Q2: done\n", encoding="utf-8")
        return {"status": "recorded", "summary": "Board updated"}

    before = snapshot(tmp_path).head
    with (
        patch.object(supervisor, "session", side_effect=session),
        patch.object(supervisor, "checks"),
    ):
        assert supervisor.cycle()
    assert calls == ["pm", "coder", "reviewer", "pm"]
    after = snapshot(tmp_path)
    assert not after.changed and after.head != before


def test_readonly_session_cannot_modify_files(tmp_path: Path) -> None:
    state = init_repo(tmp_path)
    supervisor = Supervisor(tmp_path, "cline", state, 120, "none", False)

    def invoke_fake(*args: object) -> int:
        (tmp_path / "unapproved.py").write_text("pass\n", encoding="utf-8")
        return 0

    with (
        patch("orchestration.run.invoke", side_effect=invoke_fake),
        pytest.raises(Halt, match="read-only"),
    ):
        supervisor.session("reviewer", "Review", ("pass",), read_only=True)
    assert (tmp_path / "unapproved.py").exists()


def test_terminate_tree_uses_platform_specific_process_control() -> None:
    process = MagicMock()
    process.pid = 1234
    if sys.platform == "win32":
        with patch("orchestration.session.subprocess.run") as run:
            terminate_tree(process)
        assert run.call_args.args[0] == [
            "taskkill", "/PID", "1234", "/T", "/F",
        ]
    else:
        with patch("orchestration.session.os.killpg") as killpg:
            terminate_tree(process)
        killpg.assert_called_once()
        assert killpg.call_args.args[0] == 1234
    process.wait.assert_called_once_with(timeout=15)
