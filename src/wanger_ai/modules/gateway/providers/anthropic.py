"""Anthropic Messages API. A different format, to prove that our own schema copies no vendor's.

Cloud addresses cannot be configured in v0.1, so this adapter has only met local stand-ins.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx

from wanger_ai.modules.gateway.domain import (
    FinishReason,
    GenerationRequest,
    ProviderAnswer,
    ProviderError,
    Usage,
)
from wanger_ai.modules.gateway.providers.http import post

API_VERSION = "2026-10-21"
_REASONS: dict[str | None, FinishReason] = {
    "end_turn": "stop",
    "stop_sequence": "stop",
    "max_tokens": "length",
    "model_context_window_exceeded": "length",
    "refusal": "refused",
}


class AnthropicProvider:
    name = "anthropic"
    mock = False

    def __init__(
        self, http: httpx.AsyncClient, base_url: str, models: Sequence[str], api_key: str | None
    ) -> None:
        self._http, self._url = http, f"{base_url.rstrip('/')}/v1/messages"
        self.models = tuple(models)
        self._headers = {"anthropic-version": API_VERSION} | ({"x-api-key": api_key} if api_key else {})

    async def generate(self, request: GenerationRequest) -> ProviderAnswer:
        system = "\n\n".join(m.content for m in request.messages if m.role == "system")
        body: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_output_tokens,
            "messages": [
                {"role": m.role, "content": m.content} for m in request.messages if m.role != "system"
            ],
        }
        if system:
            body["system"] = system
        answer = await post(self._http, self._url, self._headers, body)
        try:
            usage = answer.get("usage")
            return ProviderAnswer(
                "".join(block["text"] for block in answer["content"] if block["type"] == "text"),
                _REASONS.get(answer.get("stop_reason"), "other"),
                Usage(usage.get("input_tokens"), usage.get("output_tokens")) if usage else None,
            )
        except (KeyError, TypeError, AttributeError):
            raise ProviderError("invalid_response") from None
