"""Request checks and list paging required by the API doc."""

from collections import defaultdict, deque
from time import monotonic
from urllib.parse import urlparse

from fastapi import Request

from app.api.errors import ApiError

LOGIN_WINDOW_SECONDS = 60
LOGIN_LIMIT = 8
_login_attempts: dict[str, deque[float]] = defaultdict(deque)


def check_origin(request: Request) -> None:
    """Changing requests must come from this same site."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    if not request.url.path.startswith("/api/"):
        return
    origin = request.headers.get("origin")
    if not origin:
        raise ApiError(403, "FORBIDDEN", "This request needs a matching Origin header.")
    expected = f"{request.url.scheme}://{request.url.netloc}"
    if origin.rstrip("/") != expected:
        raise ApiError(403, "FORBIDDEN", "The Origin header does not match this site.")


def check_login_rate(request: Request) -> None:
    """Only failed attempts count, so a room of judges on one network can still sign in."""
    host = request.client.host if request.client else "unknown"
    now = monotonic()
    attempts = _login_attempts[host]
    while attempts and now - attempts[0] > LOGIN_WINDOW_SECONDS:
        attempts.popleft()
    if len(attempts) >= LOGIN_LIMIT:
        raise ApiError(429, "SLOW_DOWN", "Too many login attempts. Wait a moment.")


def note_failed_login(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    _login_attempts[host].append(monotonic())


def cookie_secure(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "")
    return request.url.scheme == "https" or forwarded == "https"


def page(items: list, limit: int = 20, offset: int = 0) -> dict:
    limit = min(max(limit, 1), 100)
    offset = max(offset, 0)
    return {
        "items": items[offset : offset + limit],
        "total": len(items),
        "limit": limit,
        "offset": offset,
    }


def request_origin(request: Request) -> str:
    parsed = urlparse(str(request.base_url))
    return f"{parsed.scheme}://{parsed.netloc}"
