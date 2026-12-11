"""Cline invocation and structured stage result validation."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path
from typing import Any

from orchestration.workspace import Halt

ROLES = ("pm", "researcher", "coder", "reviewer")
HARDWARE = ("none", "read-only", "known-sequence")
TASK_ID = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,31}")


def command(executable: str, role: str, timeout: int) -> list[str]:
    if role not in ROLES:
        raise ValueError("Unknown role")
    return [
        executable, "--act", "--auto-approve", "true",
        "--provider", "openai-compatible", "--model", f"agent-{role}",
        "--timeout", str(timeout), "--json",
    ]


def read_result(path: Path, statuses: tuple[str, ...]) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Halt("Missing or invalid structured result") from exc
    if not isinstance(value, dict) or value.get("status") not in statuses:
        raise Halt("Unexpected structured result status")
    if not isinstance(value.get("summary"), str) or not value["summary"].strip():
        raise Halt("Result must contain a non-empty summary")
    return value


def validate_plan(plan: dict[str, Any], hardware: str,
                  attempted: set[str]) -> None:
    if plan["status"] == "idle":
        return
    task = plan.get("task_id")
    if not isinstance(task, str) or not TASK_ID.fullmatch(task) or task in attempted:
        raise Halt("Invalid or already attempted task ID")
    if plan.get("role") not in ("researcher", "coder"):
        raise Halt("PM must assign researcher or coder")
    mode = plan.get("hardware")
    if mode not in HARDWARE or HARDWARE.index(mode) > HARDWARE.index(hardware):
        raise Halt("PM requested hardware beyond the granted permission")
    if plan["role"] == "coder" and mode != "none":
        raise Halt("Coder cannot use hardware")
    criteria = plan.get("acceptance")
    if not isinstance(criteria, list) or not criteria or not all(
        isinstance(item, str) and item.strip() for item in criteria
    ):
        raise Halt("PM must give concrete acceptance criteria")


def terminate_tree(process: subprocess.Popen[bytes]) -> None:
    """Stop this invocation, not all Cline processes on the machine."""
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
    else:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=15)


def invoke(args: list[str], root: Path, prompt: str, log: Path,
           timeout: int) -> int:
    # Stdin avoids quoting arbitrary prompts through Windows command shims.
    with log.open("xb") as output:
        process = subprocess.Popen(
            args, cwd=root, stdin=subprocess.PIPE, stdout=output,
            stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
        )
        try:
            process.communicate(prompt.encode("utf-8"), timeout=timeout + 30)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            terminate_tree(process)
            raise Halt(
                "Cline interrupted or timed out; inspect before rerunning"
            ) from exc
        if process.returncode is None:
            raise Halt("Cline did not report an exit code")
        return process.returncode
