"""Custom exceptions for Flow BT."""


class Flow2ConnectionError(Exception):
    """Raised when connection to the device fails."""


class AuthenticationError(Exception):
    """Raised when authentication with the device fails."""


class AuthWriteError(Flow2ConnectionError):
    """Raised when the time-payload AUTH write to the device fails.

    Subclasses :class:`Flow2ConnectionError` so existing
    ``except Flow2ConnectionError`` handlers keep catching it, while callers
    can also distinguish an AUTH-write failure from a general connection
    failure.
    """


class NotConnectedError(Exception):
    """Raised when an operation is attempted while disconnected."""