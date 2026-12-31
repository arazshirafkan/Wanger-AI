"""Chat completions as spoken by Ollama, vLLM and similar local servers."""

from __future__ import annotations

from collections.abc import Sequence

import httpx

from wanger_ai.modules.gateway.domain import (
    FinishReason,
    GenerationRequest,
    ProviderAnswer,
    ProviderError,
    Usage,
)
from wanger_ai.modules.gateway.providers.http import post

_REASONS: dict[str | None, FinishReason] = {"stop": "stop", "length": "length", "content_filter": "refused"}


class OpenAICompatibleProvider:
    name = "openai_compatible"
    mock = False

    def __init__(
        self, http: httpx.AsyncClient, base_url: str, models: Sequence[str], api_key: str | None
    ) -> None:
        self._http, self._url = http, f"{base_url.rstrip('/')}/chat/completions"
        self.models = tuple(models)
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    async def generate(self, request: GenerationRequest) -> ProviderAnswer:
        body = {
            "model": request.model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "max_tokens": request.max_output_tokens,
            "stream": False,
        }
        answer = await post(self._http, self._url, self._headers, body)
        try:
            choice = answer["choices"][0]
            text = choice["message"]["content"]
            usage = answer.get("usage")
            return ProviderAnswer(
                "" if text is None else text,
                _REASONS.get(choice.get("finish_reason"), "other"),
                Usage(usage.get("prompt_tokens"), usage.get("completion_tokens")) if usage else None,
            )
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError("invalid_response") from None
