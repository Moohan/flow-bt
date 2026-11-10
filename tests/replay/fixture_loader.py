"""Fixture loader for recorded BLE capture ``.hex`` files.

Parses the research-capture fixture format used by ``tests/fixtures/*.hex``.
Each fixture file contains:

  - Comment lines (prefixed with ``#``) holding metadata, GATT info,
    and command-write records.
  - A ``--- NOTIFICATIONS ---`` separator line.
  - Notification lines: ``[ISO8601 timestamp] SIZE h1 h2 ... hN``
    (one notification per line).

No real MAC addresses or AUTH_KEY values are stored in fixtures.  They are
research captures from real hardware and may contain zero notifications
(see ``docs/research/history-download.md`` and ``docs/research/live-stream.md``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_NOTIFICATION_LINE = re.compile(
    r"^\[(?P<ts>.+?)\]\s+(?P<size>\d+)\s+(?P<hex>[0-9a-fA-F][0-9a-fA-F]"
    r"(?:\s[0-9a-fA-F]{2})*)$"
)
_COMMAND_WRITE = re.compile(
    r"#\s*COMMAND WRITE:\s*\[(?P<ts>.+?)\]\s+(?P<hex>[0-9a-fA-F][0-9a-fA-F]"
    r"(?:\s[0-9a-fA-F]{2})*)"
)


@dataclass
class Notification:
    """A single recorded DATA notification."""

    timestamp: str
    size: int
    data: bytes


@dataclass
class CommandWrite:
    """A single recorded GATT characteristic write."""

    timestamp: str
    data: bytes


@dataclass
class FixtureData:
    """Parsed contents of a ``.hex`` fixture file."""

    session_id: str = ""
    path: Path = field(default_factory=Path)
    command_writes: list[CommandWrite] = field(default_factory=list)
    notifications: list[Notification] = field(default_factory=list)
    gatt_lines: list[str] = field(default_factory=list)
    comment_lines: list[str] = field(default_factory=list)

    @property
    def total_notifications(self) -> int:
        """Return the number of parsed notifications."""
        return len(self.notifications)


def load_fixture(path: str | Path) -> FixtureData:
    """Parse a ``.hex`` fixture file into :class:`FixtureData`.

    Args:
        path: Path to the fixture file.

    Returns:
        Parsed fixture data with notifications, command writes, and GATT lines.

    Raises:
        FileNotFoundError: If *path* does not exist.
    """
    path = Path(path)
    data = FixtureData(session_id=path.stem, path=path)

    in_notifications = False
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if line == "--- NOTIFICATIONS ---":
            in_notifications = True
            continue

        if in_notifications:
            match = _NOTIFICATION_LINE.match(line)
            if match:
                hex_bytes = bytes.fromhex(match.group("hex").replace(" ", ""))
                data.notifications.append(
                    Notification(
                        timestamp=match.group("ts"),
                        size=int(match.group("size")),
                        data=hex_bytes,
                    )
                )
            continue

        # Comment / metadata section
        data.comment_lines.append(line)
        if line.startswith("# COMMAND WRITE:"):
            match = _COMMAND_WRITE.match(line)
            if match:
                data.command_writes.append(
                    CommandWrite(
                        timestamp=match.group("ts"),
                        data=bytes.fromhex(match.group("hex").replace(" ", "")),
                    )
                )
        elif line.startswith(("CHAR ", "SERVICE ")):
            data.gatt_lines.append(line)

    return data
