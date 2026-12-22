import os
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

REVIEWER = "Test Reviewer"


def sign_in(client: TestClient, name: str = REVIEWER) -> None:
    body = {"name": name, "access_code": os.environ.get("ACCESS_CODE", "")}
    assert client.post("/api/session", json=body).status_code == 200


@pytest.fixture(scope="session")
def app() -> FastAPI:
    """The real application. Only available on the isolated test stack."""
    if os.environ.get("TEST_STACK") != "1":
        pytest.skip("Integration tests run only on docker-compose.test.yml, never on saved reviews.")
    from app.main import app as application

    return application


@pytest.fixture(scope="module")
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        sign_in(test_client)
        yield test_client
