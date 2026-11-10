"""Custom exceptions for Flow BT."""


class Flow2ConnectionError(Exception):
    """Raised when connection to the device fails."""


class AuthenticationError(Exception):
    """Raised when authentication with the device fails."""


class NotConnectedError(Exception):
    """Raised when an operation is attempted while disconnected."""