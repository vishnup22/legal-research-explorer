import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from psycopg.conninfo import conninfo_to_dict
from pydantic import ValidationError

from app import auth
from app.settings import Settings
from app.stores.postgres import PostgresStore


def test_postgres_password_may_contain_special_characters() -> None:
    settings = Settings(postgres_password="p@ss/w:rd #1% 'x'")  # noqa: S106
    assert conninfo_to_dict(settings.postgres_dsn)["password"] == "p@ss/w:rd #1% 'x'"


def test_postgres_table_allowlist() -> None:
    store = PostgresStore.__new__(PostgresStore)
    with pytest.raises(ValueError, match="Unknown table"):
        store.table_preview("users;drop table documents")


def test_other_computers_need_an_access_code() -> None:
    with pytest.raises(ValidationError, match="Set ACCESS_CODE"):
        Settings(bind_address="0.0.0.0", access_code="")  # noqa: S104
    with pytest.raises(ValidationError, match="at least 8"):
        Settings(access_code="short")
    assert Settings(bind_address="0.0.0.0", access_code="long enough").access_code  # noqa: S104


def test_session_cannot_be_altered_or_outlive_its_time(monkeypatch: pytest.MonkeyPatch) -> None:
    token = auth.create_session("A. Reviewer")
    assert auth.session_name(token) == "A. Reviewer"
    other = auth.create_session("Someone Else")
    assert auth.session_name(other.split(".")[0] + "." + token.split(".")[1]) is None
    assert auth.session_name("é.é") is None
    assert auth.session_name(None) is None
    later = time.time() + auth.LIFETIME_SECONDS + 1
    monkeypatch.setattr(time, "time", lambda: later)
    assert auth.session_name(token) is None


def test_signing_out_ends_only_that_session_on_the_server() -> None:
    """Regression: signing out only deleted the browser's cookie; a copy of it kept working."""
    token, other = auth.create_session("A. Reviewer"), auth.create_session("A. Reviewer")
    auth.end_session(token)
    assert auth.session_name(token) is None
    assert auth.session_name(other) == "A. Reviewer"
    auth.end_session("forged.token")  # Ignored, and does not raise.
    assert auth.session_name(other) == "A. Reviewer"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_wrong_access_codes_are_limited_per_client() -> None:
    """Regression: wrong codes were only delayed, so many attempts at once were never limited."""
    clock = FakeClock()
    limiter = auth.SignInLimiter(limit=3, window_seconds=60, clock=clock)
    assert [limiter.check("a", correct=False).accepted for _ in range(3)] == [False] * 3
    # At the limit even the right code is refused, and the wait is stated.
    assert limiter.check("a", correct=True) == auth.CodeCheck(accepted=False, retry_after=60)
    assert limiter.check("b", correct=True).accepted  # Other clients are unaffected.

    clock.now += 30
    assert limiter.check("a", correct=True).retry_after == 30
    clock.now += 30  # The oldest wrong attempt has expired.
    assert limiter.check("a", correct=True) == auth.CodeCheck(accepted=True)
    # Success clears the count.
    assert [limiter.check("a", correct=False).retry_after for _ in range(3)] == [0, 0, 0]


def test_wrong_access_codes_sent_at_once_are_all_counted() -> None:
    limiter = auth.SignInLimiter(limit=5, window_seconds=60)
    with ThreadPoolExecutor(16) as pool:
        results = list(pool.map(lambda _: limiter.check("a", correct=False), range(40)))
    assert sum(not result.retry_after for result in results) == 5
    assert sum(bool(result.retry_after) for result in results) == 35
