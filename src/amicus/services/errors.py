"""Errors a request can be refused with. Messages are fixed text, never data."""


class RejectionError(Exception):
    """A rule refused the request (422)."""

    status_code = 422

    def __init__(self, code: str, message: str):
        super().__init__(code)
        self.code = code
        self.message = message


class NotFoundError(RejectionError):
    """The record does not exist or the User cannot reach it (404)."""

    status_code = 404

    def __init__(self) -> None:
        super().__init__("not_found", "Not found.")


class ForbiddenError(RejectionError):
    status_code = 403

    def __init__(self, message: str) -> None:
        super().__init__("forbidden", message)
