"""Custom exceptions for Flow BT."""


class Flow2Error(Exception):
    """Base exception for Flow BT library errors."""


class Flow2ConnectionError(Flow2Error):
    """Raised when connection to the device fails."""


class AuthenticationError(Flow2Error):
    """Raised when authentication with the device fails."""


class AuthWriteError(Flow2ConnectionError, AuthenticationError):
    """Raised when the time-payload AUTH write to the device fails.

    Subclasses :class:`Flow2ConnectionError` so existing
    ``except Flow2ConnectionError`` handlers keep catching it, while callers
    can also distinguish an AUTH-write failure from a general connection
    failure.
    """


class NotConnectedError(Flow2Error):
    """Raised when an operation is attempted while disconnected."""