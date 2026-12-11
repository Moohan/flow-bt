"""Bounded serial Cline supervisor. No physical hardware or API calls itself."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from orchestration.session import (
    HARDWARE,
    command,
    invoke,
    read_result,
    validate_plan,
)
from orchestration.workspace import (
    Halt,
    check_scope,
    content_fingerprint,
    git,
    paths,
    same_ref,
    snapshot,
)

ROOT = Path(__file__).resolve().parents[1]
BOARD = "docs/TASKS.md"
CHECKS = (
    ("ruff", "check", "src", "tests", "research", "orchestration"),
    ("mypy", "src", "tests", "research", "orchestration", "--ignore-missing-imports"),
    ("pytest", "-q"),
)


class Supervisor:
    def __init__(self, root: Path, executable: str, run_dir: Path,
                 timeout: int, hardware: str, commit: bool) -> None:
        self.root = root
        self.executable = executable
        self.run_dir = run_dir
        self.timeout = timeout
        self.hardware = hardware
        self.commit = commit
        self.attempted: set[str] = set()
        self.counter = 0

    def record(self, **fields: object) -> None:
        row = {"utc": datetime.now(UTC).isoformat(), **fields}
        with (self.run_dir / "events.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)

    def session(self, role: str, mission: str, statuses: tuple[str, ...],
                *, read_only: bool = False, retry: bool = True) -> dict[str, Any]:
        initial = snapshot(self.root)
        for attempt in range(2 if retry else 1):
            self.counter += 1
            tag = f"{self.counter:03d}-{role}"
            result = self.run_dir / f"{tag}.result.json"
            log = self.run_dir / f"{tag}.log"
            relative = result.relative_to(self.root).as_posix()
            prompt = (
                f"Read .clinerules/00-project.md, .clinerules/01-workflow.md and "
                f"orchestration/roles/{role}.md. Act only as {role}.\n"
                f"Do not spawn agents, launch background work, stage/commit or push. "
                f"Your only allowed result statuses are {', '.join(statuses)}. "
                f"Write exactly one JSON object to {relative}; include status "
                f"and nonempty summary. Do not include raw captures or credentials.\n"
                f"{mission}\n"
                "Verify the result file exists before ending this session."
            )
            self.record(stage=tag, role=role, attempt=attempt + 1, event="start")
            code = invoke(command(self.executable, role, self.timeout),
                          self.root, prompt, log, self.timeout)
            after = snapshot(self.root)
            same_ref(initial, after)
            if read_only and initial != after:
                raise Halt(f"{role} modified the workspace in a read-only phase")
            self.record(stage=tag, exit_code=code, event="exit")
            try:
                if code:
                    raise Halt(f"Cline exited with code {code}")
                value = read_result(result, statuses)
            except Halt:
                if not retry or attempt or initial != after:
                    raise
                # Retry the same role alias; provider failover belongs to LiteLLM.
                self.record(
                    stage=tag, event="retry", reason="no edits; invalid/failed run"
                )
                time.sleep(10)
                continue
            return value
        raise Halt("Session exhausted its bounded retries")

    def checks(self) -> None:
        for check in CHECKS:
            self.counter += 1
            name = check[0]
            log = self.run_dir / f"{self.counter:03d}-{name}.log"
            with log.open("xb") as handle:
                code = subprocess.run(
                    [sys.executable, "-m", *check], cwd=self.root,
                    stdout=handle, stderr=subprocess.STDOUT,
                    timeout=self.timeout, check=False,
                ).returncode
            self.record(check=name, exit_code=code)
            if code:
                raise Halt(f"{name} failed; see {log.name}")

    def cycle(self) -> bool:
        start = snapshot(self.root)
        self.existing_fixtures = paths(
            git(self.root, "ls-files", "-z", "tests/fixtures/")
        )
        if start.changed or start.staged:
            raise Halt("Working tree must be clean at the start of a cycle")
        plan = self.session(
            "pm",
            "PLAN ONLY. Read the board; select one small actionable task. "
            f"Hardware permission ceiling: {self.hardware}. "
            f"Already attempted in this run: {sorted(self.attempted)}. "
            "If none is safe, return idle. Otherwise return ready with task_id "
            "(board ID or scoped subtask), role, hardware (none/read-only/"
            "known-sequence), summary and acceptance (array of strings). "
            "Do not edit any tracked or untracked project files.",
            ("ready", "idle"), read_only=True,
        )
        validate_plan(plan, self.hardware, self.attempted)
        if plan["status"] == "idle":
            self.record(event="idle", reason=plan["summary"])
            return False
        task, role, mode = plan["task_id"], plan["role"], plan["hardware"]
        self.attempted.add(task)
        mission = json.dumps(plan, ensure_ascii=False)
        worker = self.session(
            role, f"Execute this plan: {mission}. Return done or blocked, "
            "with summary, evidence references, tests actually run and limitations.",
            ("done", "blocked"), retry=mode == "none",
        )
        after = snapshot(self.root)
        same_ref(start, after)
        check_scope(role, after.changed, self.existing_fixtures)
        if worker["status"] == "blocked":
            self.record(task=task, event="blocked", reason=worker["summary"])
            if after.changed:
                raise Halt(
                    "Blocked task has unreviewed edits; preserved for inspection"
                )
            return True
        if not after.changed:
            raise Halt("Worker reported done without a tracked deliverable")
        for correction in range(2):
            review = self.session(
                "reviewer", f"Review plan {mission} and worker result "
                f"{json.dumps(worker, ensure_ascii=False)}. Inspect actual diff, "
                "evidence and tests. Return pass or changes, with summary, "
                "actionable findings and limitations.", ("pass", "changes"),
                read_only=True,
            )
            if review["status"] == "pass":
                break
            if correction:
                raise Halt("Review still has blockers; preserving uncommitted edits")
            worker = self.session(
                role, f"Fix review findings: {json.dumps(review, ensure_ascii=False)}. "
                f"Original plan: {mission}. Correction is offline only; "
                "do not repeat a hardware experiment. Return done or blocked.",
                ("done", "blocked"),
            )
            if worker["status"] != "done":
                raise Halt("Correction blocked; preserving changes")
            check_scope(role, snapshot(self.root).changed, self.existing_fixtures)
        approved = snapshot(self.root)
        if not approved.changed:
            raise Halt("Nothing remains to review")
        self.checks()
        if snapshot(self.root) != approved:
            raise Halt("Validation changed the reviewed files")
        # Final board update may not modify any reviewed deliverables.
        board_before = (self.root / BOARD).read_bytes()
        self.session(
            "pm", f"FINALISE task {task}. Plan: {mission}. "
            f"Worker: {json.dumps(worker, ensure_ascii=False)}. "
            f"Review: {json.dumps(review, ensure_ascii=False)}. "
            "Supervisor checks passed. Update only docs/TASKS.md with the actual "
            "scoped outcome, evidence and remaining blockers; return recorded.",
            ("recorded",),
        )
        final = snapshot(self.root)
        board = self.root / BOARD
        board_after = board.read_bytes()
        # Compare reviewed files without changing anything on disk.
        if final.changed - {BOARD} != approved.changed:
            raise Halt("PM changed paths outside the board")
        if (
            content_fingerprint(self.root, final.changed - {BOARD})
            != approved.fingerprint
        ):
            raise Halt("PM modified reviewed content")
        if board_before == board_after:
            raise Halt("PM did not record the task outcome on the board")
        same_ref(start, final)
        if self.commit:
            git(
                self.root, "--literal-pathspecs", "add", "-A", "--",
                *sorted(final.changed),
            )
            staged = snapshot(self.root)
            if (
                staged.staged != final.changed
                or staged.fingerprint != final.fingerprint
                or git(self.root, "diff", "--name-only", "-z")
            ):
                raise Halt("Staged content differs from approved changes")
            git(self.root, "commit", "-m", f"harness: {task} reviewed increment")
            self.record(task=task, event="committed",
                        head=git(self.root, "rev-parse", "HEAD").decode().strip())
        else:
            self.record(task=task, event="reviewed", commit=False)
        return True


def positive(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=positive, default=1)
    parser.add_argument("--timeout", type=positive, default=1800,
                        help="seconds per Cline session/check")
    parser.add_argument("--hardware", choices=HARDWARE, default="none")
    parser.add_argument("--commit", action="store_true",
                        help="allow reviewed local commits on a dedicated branch")
    args = parser.parse_args()
    if args.cycles > 1 and not args.commit:
        parser.error("Multiple cycles require --commit")
    executable = shutil.which("cline")
    if executable is None:
        parser.error("Cline CLI not found on PATH; configure it first")
    initial = snapshot(ROOT)
    if (
        initial.changed or initial.staged
        or initial.branch in {b"", b"main", b"agent-harness"}
    ):
        parser.error("Use a clean, dedicated local work branch; no automatic switching")
    state = ROOT / ".harness"
    state.mkdir(exist_ok=True)
    lock = state / "active.lock"
    try:
        with lock.open("x", encoding="utf-8") as handle:
            handle.write(str(os.getpid()))
    except FileExistsError:
        parser.error(
            "Supervisor lock exists; verify no run is active before removing it"
        )
    try:
        run_dir = state / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        run_dir.mkdir()
        supervisor = Supervisor(ROOT, executable, run_dir, args.timeout,
                                args.hardware, args.commit)
        for _ in range(args.cycles):
            if not supervisor.cycle():
                break
        print(f"Run records: {run_dir}")
        return 0
    except (Halt, OSError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        print(f"Stopped; inspect .harness/ and Git status: {exc}", file=sys.stderr)
        return 1
    finally:
        lock.unlink()


if __name__ == "__main__":
    raise SystemExit(main())
