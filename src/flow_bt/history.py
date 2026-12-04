"""Public result of a best-effort history download."""

from dataclasses import dataclass
from enum import StrEnum


class HistoryTermination(StrEnum):
    """Why a history attempt ended; none proves device-side completeness."""

    SILENCE = "silence"
    DEADLINE = "deadline"
    DISCONNECTED = "disconnected"


@dataclass(frozen=True, slots=True)
class HistoryDownload:
    """Raw bytes received during a history attempt and its termination reason.

    A silence timeout is not an authoritative end-of-history marker. Bytes
    may contain incomplete records or live-shaped DATA; retain them for
    reanalysis. Status hints have unknown device-side semantics.
    """

    data: bytes
    termination: HistoryTermination
    last_status: int | None = None
