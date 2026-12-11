"""Git snapshot and role-scope checks for the local supervisor."""

from __future__ import annotations

import hashlib
import os
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path


class Halt(RuntimeError):
    """Stop safely and leave the workspace and local logs intact."""


def git(root: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=root)


def paths(raw: bytes) -> set[str]:
    return {os.fsdecode(item) for item in raw.split(b"\0") if item}


@dataclass(frozen=True)
class Snapshot:
    head: bytes
    branch: bytes
    staged: frozenset[str]
    changed: frozenset[str]
    fingerprint: str


def content_fingerprint(root: Path, names: set[str] | frozenset[str]) -> str:
    """Hash paths and working-tree bytes, independent of index staging."""
    digest = hashlib.sha256()
    for name in sorted(names):
        path = root / name
        digest.update(os.fsencode(name) + b"\0")
        if path.is_symlink():
            raise Halt(f"Unexpected symlink in change set: {name}")
        if not path.exists():
            digest.update(b"deleted\0")
            continue
        if not path.is_file():
            raise Halt(f"Unexpected filesystem entry: {name}")
        mode = stat.S_IMODE(path.stat().st_mode)
        digest.update(f"file:{mode:o}:".encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def snapshot(root: Path) -> Snapshot:
    tracked = paths(git(root, "diff", "--name-only", "--no-renames", "-z", "HEAD"))
    staged = paths(git(root, "diff", "--cached", "--name-only", "--no-renames", "-z"))
    untracked = paths(git(root, "ls-files", "--others", "--exclude-standard", "-z"))
    changed = frozenset(tracked | staged | untracked)
    return Snapshot(
        git(root, "rev-parse", "HEAD").strip(),
        git(root, "branch", "--show-current").strip(),
        frozenset(staged), changed, content_fingerprint(root, changed),
    )


def same_ref(before: Snapshot, after: Snapshot) -> None:
    if before.head != after.head or before.branch != after.branch or after.staged:
        raise Halt("A session changed HEAD, branch or index; inspect manually")


def check_scope(role: str, changed: set[str] | frozenset[str],
                existing_fixtures: set[str]) -> None:
    prefixes = {
        "researcher": ("research/", "docs/research/", "tests/fixtures/"),
        "coder": ("src/", "tests/", "research/", "docs/research/"),
    }
    for name in changed:
        if name in existing_fixtures:
            raise Halt(f"Existing recorded fixture changed: {name}")
        if name.startswith(prefixes[role]):
            continue
        if role == "coder" and name in {"README.md", "pyproject.toml"}:
            continue
        raise Halt(f"Out-of-scope change by {role}: {name}")
