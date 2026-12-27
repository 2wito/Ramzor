"""Refuses abusive HTTP requests before they reach the application."""

import asyncio
import time
from collections import OrderedDict
from collections.abc import Callable
from urllib.parse import urlsplit

from fastapi import FastAPI
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .http_errors import error_response

MAX_BODY_BYTES = 16 * 1024
BODY_TIMEOUT_SECONDS = 10
BURST_SECONDS = 4
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def add_http_protection(app: FastAPI, rate_limit: int) -> None:
    """Add the guards. The one added last runs first."""
    app.add_middleware(BodyGuard)
    app.add_middleware(OriginGuard)
    if rate_limit:
        limiter = RateLimiter(rate=rate_limit, burst=rate_limit * BURST_SECONDS)
        app.add_middleware(RateGuard, limiter=limiter)


class RateLimiter:
    """Token bucket per client. Used only from the event loop, so it needs no lock."""

    def __init__(
        self,
        rate: float,
        burst: float,
        max_clients: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._rate = rate
        self._burst = burst
        self._max_clients = max_clients
        self._clock = clock
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def __len__(self) -> int:
        return len(self._buckets)

    def allow(self, client: str) -> bool:
        now = self._clock()
        tokens, updated = self._buckets.pop(client, (self._burst, now))
        tokens = min(self._burst, tokens + (now - updated) * self._rate)
        allowed = tokens >= 1
        self._buckets[client] = (tokens - 1 if allowed else tokens, now)
        if len(self._buckets) > self._max_clients:
            self._buckets.popitem(last=False)
        return allowed


class RateGuard:
    def __init__(self, app: ASGIApp, limiter: RateLimiter) -> None:
        self._app = app
        self._limiter = limiter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not self._limiter.allow(_client_address(scope)):
            response = error_response(
                429, "rate_limited", "Too many requests", {"Retry-After": "1"}
            )
            return await response(scope, receive, send)
        await self._app(scope, receive, send)


class OriginGuard:
    """Stops other web sites from sending changes through a visitor's browser."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and _is_foreign_write(scope):
            response = error_response(
                403, "foreign_origin", "Changes from another site are not allowed"
            )
            return await response(scope, receive, send)
        await self._app(scope, receive, send)


class BodyGuard:
    """Reads the whole body first, within a size and a time limit."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self._app(scope, receive, send)
        close = {"Connection": "close"}
        try:
            async with asyncio.timeout(BODY_TIMEOUT_SECONDS):
                body = await _read_body(receive)
        except _ClientDisconnected:
            return
        except _BodyTooLarge:
            message = f"The body is larger than {MAX_BODY_BYTES} bytes"
            response = error_response(413, "body_too_large", message, close)
            return await response(scope, receive, send)
        except TimeoutError:
            message = "The request body took too long to arrive"
            response = error_response(408, "request_timeout", message, close)
            return await response(scope, receive, send)
        await self._app(scope, _replay(body, receive), send)


class _BodyTooLarge(Exception):
    pass


class _ClientDisconnected(Exception):
    pass


async def _read_body(receive: Receive) -> bytes:
    body = b""
    more = True
    while more:
        message = await receive()
        if message["type"] == "http.disconnect":
            raise _ClientDisconnected
        body += message.get("body", b"")
        if len(body) > MAX_BODY_BYTES:
            raise _BodyTooLarge
        more = message.get("more_body", False)
    return body


def _replay(body: bytes, receive: Receive) -> Receive:
    """Hand the body over once, then go back to the real connection."""
    delivered = False

    async def replay() -> Message:
        nonlocal delivered
        if delivered:
            return await receive()
        delivered = True
        return {"type": "http.request", "body": body, "more_body": False}

    return replay


def _is_foreign_write(scope: Scope) -> bool:
    headers = Headers(scope=scope)
    origin = headers.get("origin")
    if scope["method"] in SAFE_METHODS or origin is None:
        return False
    return urlsplit(origin).netloc != headers.get("host")


def _client_address(scope: Scope) -> str:
    client = scope.get("client")
    return client[0] if client else "unknown"
