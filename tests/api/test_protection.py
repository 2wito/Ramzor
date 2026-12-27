"""Abusive traffic is refused early, in the common error shape."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from traffic_service.main import create_app
from traffic_service.shared import http_protection
from traffic_service.shared.errors import StorageBusy
from traffic_service.shared.http_protection import (
    MAX_BODY_BYTES,
    BodyGuard,
    RateLimiter,
)
from traffic_service.shared.write_queue import SqliteWriteQueue

URL = "/traffic-lights"


def assert_error(response, status, code) -> None:
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def patch_url(client) -> str:
    return f"{URL}/{client.post(URL, json={"name": "Main"}).json()['id']}/state"


@pytest.mark.parametrize("in_chunks", [False, True])
def test_oversized_body_is_refused(client, in_chunks) -> None:
    body = b"x" * (MAX_BODY_BYTES + 1)

    response = client.patch(
        patch_url(client), content=iter([body[:100], body[100:]]) if in_chunks else body
    )

    assert_error(response, 413, "body_too_large")


def test_body_at_the_limit_reaches_validation(client) -> None:
    response = client.patch(
        patch_url(client),
        content=b'{"state": "green"}'.ljust(MAX_BODY_BYTES),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 200


def run_guard(receive) -> list[dict]:
    sent = []

    async def send(message):
        sent.append(message)

    async def app(*_):
        raise AssertionError("an incomplete request must not reach the application")

    asyncio.run(BodyGuard(app)({"type": "http", "headers": []}, receive, send))
    return sent


def test_slow_body_is_cut_off(monkeypatch) -> None:
    monkeypatch.setattr(http_protection, "BODY_TIMEOUT_SECONDS", 0.05)

    async def never_finishes():
        await asyncio.sleep(0.01)
        return {"type": "http.request", "body": b"", "more_body": True}

    assert run_guard(never_finishes)[0]["status"] == 408


def test_client_that_disconnects_mid_body_is_ignored() -> None:
    async def disconnects():
        return {"type": "http.disconnect"}

    assert run_guard(disconnects) == []


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://testserver:99"])
def test_write_from_another_site_is_refused(client, origin) -> None:
    assert_error(client.post(URL, json={"name": "Main"}, headers={"Origin": origin}), 403, "foreign_origin")
    assert client.get(URL).json()["items"] == []


def test_own_page_and_reads_are_allowed(client) -> None:
    assert client.post(URL, json={"name": "Main"}, headers={"Origin": "http://testserver"}).status_code == 201
    assert client.get(URL, headers={"Origin": "https://other.example"}).status_code == 200


def test_page_cannot_be_framed(client) -> None:
    assert "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]


def test_flood_is_limited(db_path, monkeypatch) -> None:
    monkeypatch.setenv("TRAFFIC_RATE_LIMIT", "1")
    with TestClient(create_app(db_path)) as client:
        responses = [client.get(URL) for _ in range(10)]

    assert responses[0].status_code == 200
    assert_error(responses[-1], 429, "rate_limited")
    assert responses[-1].headers["retry-after"] == "1"


def test_limit_can_be_turned_off(db_path, monkeypatch) -> None:
    monkeypatch.setenv("TRAFFIC_RATE_LIMIT", "0")
    with TestClient(create_app(db_path)) as client:
        assert {client.get("/").status_code for _ in range(300)} == {200}


def test_limiter_counts_each_client_and_refills() -> None:
    now = 0.0
    limiter = RateLimiter(rate=1, burst=2, clock=lambda: now)

    assert [limiter.allow("a") for _ in range(3)] == [True, True, False]
    assert limiter.allow("b")
    now = 1.0
    assert [limiter.allow("a") for _ in range(2)] == [True, False]
    now = 1000.0
    assert [limiter.allow("a") for _ in range(3)] == [True, True, False]


def test_limiter_memory_is_bounded() -> None:
    limiter = RateLimiter(rate=1, burst=1, max_clients=10)

    for number in range(1000):
        limiter.allow(str(number))

    assert len(limiter) == 10


def test_busy_storage_is_a_temporary_error(client, monkeypatch) -> None:
    def busy(*_):
        raise StorageBusy("busy")

    monkeypatch.setattr(SqliteWriteQueue, "run", busy)

    response = client.post(URL, json={"name": "Main"})

    assert_error(response, 503, "storage_busy")
    assert response.headers["retry-after"] == "1"
