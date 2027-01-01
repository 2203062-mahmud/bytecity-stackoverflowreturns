"""Errors from the Byte City API."""


class CityError(Exception):
    """Byte City answered with an error."""

    def __init__(self, status: int, code: str, message: str, body: dict | None = None) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message
        self.body = body or {}


class OutcomeUnknownError(Exception):
    """There was no clear answer, so the request may or may not have worked."""
