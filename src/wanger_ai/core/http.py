"""The outermost layer: ids, size limit, request log and the last safety net for unexpected errors."""

from __future__ import annotations

import logging
import re
import time
import uuid

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from wanger_ai.core.errors import error_body
from wanger_ai.core.logging import correlation_id, request_id

log = logging.getLogger(__name__)
_CORRELATION = re.compile(r"[A-Za-z0-9._-]{8,64}")


class _TooLarge(Exception):
    pass


async def _read(receive: Receive, limit: int) -> list[Message]:
    """The whole body, counted as it arrives: Content-Length is only a claim."""
    messages: list[Message] = []
    size = 0
    while True:
        message = await receive()
        messages.append(message)
        size += len(message.get("body", b""))
        if size > limit:
            raise _TooLarge
        if message["type"] != "http.request" or not message.get("more_body", False):
            return messages


class RequestContext:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        own = uuid.uuid4().hex
        given = Headers(scope=scope).get("x-correlation-id", "")
        correlation = given if _CORRELATION.fullmatch(given) else own
        tokens = request_id.set(own), correlation_id.set(correlation)
        status = 0

        async def send_with_ids(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"], headers["X-Correlation-ID"] = own, correlation
                headers["Cache-Control"], headers["X-Content-Type-Options"] = "no-store", "nosniff"
            await send(message)

        try:
            await self._handle(scope, receive, send_with_ids)
        except Exception:
            log.exception("unexpected error")
            if status:  # the answer has begun; it cannot be replaced
                raise
            body = error_body("internal_error", "Something went wrong")
            await JSONResponse(body, 500)(scope, receive, send_with_ids)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            milliseconds = round((time.perf_counter() - started) * 1000)
            log.info(
                "request",
                extra={
                    "method": scope["method"],
                    "route": route,
                    "status": status,
                    "duration_ms": milliseconds,
                },
            )
            request_id.reset(tokens[0])
            correlation_id.reset(tokens[1])

    async def _handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            waiting = await _read(receive, self.max_bytes)
        except _TooLarge:
            body = error_body("request_too_large", "The request is too large", {"max_bytes": self.max_bytes})
            await JSONResponse(body, 413)(scope, receive, send)
            return

        async def replay() -> Message:
            return waiting.pop(0) if waiting else await receive()

        await self.app(scope, replay, send)
