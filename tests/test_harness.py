"""Offline tests for the role-routed Cline supervisor."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from orchestration.run import Halt, check_scope, command, read_result, validate_plan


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
