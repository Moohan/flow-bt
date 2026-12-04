"""Flow 2 BLE Protocol Client.

A Python client library for interacting with Flow 2 air quality monitors via
Bluetooth Low Energy.
"""

from .client import DataCallback, Flow2Client
from .exceptions import (
    AuthenticationError,
    AuthWriteError,
    Flow2ConnectionError,
    Flow2Error,
    NotConnectedError,
)
from .history import HistoryDownload, HistoryTermination
from .protocol import HistoryRecord, parse_history_records

__version__ = "0.1.0"
__all__ = [
    "AuthenticationError",
    "AuthWriteError",
    "DataCallback",
    "Flow2Client",
    "Flow2ConnectionError",
    "Flow2Error",
    "HistoryDownload",
    "HistoryRecord",
    "HistoryTermination",
    "NotConnectedError",
    "parse_history_records",
]