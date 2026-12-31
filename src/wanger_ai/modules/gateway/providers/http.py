"""What all HTTP adapters share: a bounded answer and one mapping from status to error."""

from __future__ import annotations

import json
from typing import Any

import httpx

from wanger_ai.modules.gateway.domain import ErrorCategory, ProviderError

_MAX_ANSWER_BYTES = 4 * 1024 * 1024


def category(status: int) -> ErrorCategory:
    if status == 429:
        return "rate_limited"
    if status in {408, 504}:
        return "timeout"
    if status >= 500:
        return "unavailable"
    if status in {400, 404, 409, 413, 422}:
        return "rejected"
    return "internal"  # a wrong key, no credit or a redirect: our configuration, not the caller's request


async def post(http: httpx.AsyncClient, url: str, headers: dict[str, str], body: dict[str, Any]) -> Any:
    received = bytearray()
    try:
        async with http.stream("POST", url, headers=headers, json=body) as response:
            if response.status_code != 200:
                raise ProviderError(category(response.status_code))
            async for chunk in response.aiter_bytes():
                received += chunk
                if len(received) > _MAX_ANSWER_BYTES:
                    raise ProviderError("invalid_response")
    except httpx.TimeoutException:
        raise ProviderError("timeout") from None
    except httpx.HTTPError:
        raise ProviderError("unavailable") from None
    try:
        return json.loads(received)
    except ValueError:
        raise ProviderError("invalid_response") from None
