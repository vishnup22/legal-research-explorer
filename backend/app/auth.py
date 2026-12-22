"""Sign-in. Every review is recorded under the name given here."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections.abc import Callable
from typing import Annotated, Any, NamedTuple

from fastapi import Depends, HTTPException, Request

from app.settings import settings

COOKIE = "legal_research_session"
LIFETIME_SECONDS = 12 * 60 * 60

# Made at startup, so a restart signs everyone out and no key has to be stored.
_KEY = secrets.token_bytes(32)

# Sessions that have not been signed out, by session id, with the time each expires. Kept in
# this process like the key above: the application runs as one process, and a restart already
# ends every session. Signing out removes the session here, so a copy of its cookie stops working.
_ACTIVE: dict[str, float] = {}
_ACTIVE_LOCK = threading.Lock()


def _signature(body: str) -> str:
    return hmac.new(_KEY, body.encode(), hashlib.sha256).hexdigest()


def create_session(name: str) -> str:
    session_id, now = secrets.token_urlsafe(16), time.time()
    expires = now + LIFETIME_SECONDS
    with _ACTIVE_LOCK:
        for old_id in [key for key, ends in _ACTIVE.items() if ends <= now]:
            del _ACTIVE[old_id]
        _ACTIVE[session_id] = expires
    content = json.dumps({"id": session_id, "name": name, "expires": expires})
    body = base64.urlsafe_b64encode(content.encode()).decode()
    return f"{body}.{_signature(body)}"


def _open_session(token: str | None) -> dict[str, Any] | None:
    """The session's content, or None if the cookie is missing, altered, expired, or signed out."""
    body, _, signature = (token or "").partition(".")
    if not body or not hmac.compare_digest(signature.encode(), _signature(body).encode()):
        return None
    try:
        content = json.loads(base64.urlsafe_b64decode(body))
    except (binascii.Error, ValueError):
        return None
    if content["expires"] <= time.time() or content["id"] not in _ACTIVE:
        return None
    return dict(content)


def session_name(token: str | None) -> str | None:
    content = _open_session(token)
    return str(content["name"]) if content else None


def end_session(token: str | None) -> None:
    """Sign out on the server. Only a genuine, current session can be ended."""
    content = _open_session(token)
    if content:
        with _ACTIVE_LOCK:
            _ACTIVE.pop(content["id"], None)


def access_code_matches(code: str) -> bool:
    return hmac.compare_digest(code.encode(), settings.access_code.encode())


class CodeCheck(NamedTuple):
    accepted: bool
    # Above 0 when the client has made too many wrong attempts and must wait this many seconds.
    retry_after: float = 0.0


class SignInLimiter:
    """Limits wrong access codes per client.

    The limit is checked and a wrong attempt is counted under one lock, so attempts sent at the
    same moment are counted one by one and cannot all get in before the limit applies. A client at
    the limit is refused even with the right code, until its oldest wrong attempt is old enough.
    """

    def __init__(
        self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit, self.window, self.clock = limit, window_seconds, clock
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, client: str, correct: bool) -> CodeCheck:
        now = self.clock()
        with self._lock:
            recent = [at for at in self._failures.get(client, []) if now - at < self.window]
            if len(recent) >= self.limit:
                self._failures[client] = recent
                return CodeCheck(accepted=False, retry_after=recent[0] + self.window - now)
            if correct:
                self._failures.pop(client, None)
                return CodeCheck(accepted=True)
            self._failures[client] = [*recent, now]
            # Forget clients whose wrong attempts are all old, so memory stays small.
            for other in [key for key, times in self._failures.items() if now - times[-1] >= self.window]:
                del self._failures[other]
            return CodeCheck(accepted=False)


# 10 wrong codes in 15 minutes from one client.
sign_in_limiter = SignInLimiter(limit=10, window_seconds=15 * 60)


def client_address(request: Request) -> str:
    """The visitor's address. nginx sets X-Real-IP to the address it received the request from;
    only this computer can reach the backend without nginx, because its port is bound locally."""
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")


def require_reviewer(request: Request) -> str:
    name = session_name(request.cookies.get(COOKIE))
    if name is None:
        raise HTTPException(status_code=401, detail="Please sign in.")
    return name


Reviewer = Annotated[str, Depends(require_reviewer)]
