"""MOCK provider: deterministic, offline, free. The model name chooses the behaviour, never the prompt."""

from __future__ import annotations

import asyncio

from wanger_ai.modules.gateway.domain import GenerationRequest, ProviderAnswer, ProviderError, Usage


class MockProvider:
    name = "mock"
    mock = True
    models = ("text-1", "no-usage", "error", "timeout", "invalid")

    async def generate(self, request: GenerationRequest) -> ProviderAnswer:
        match request.model:
            case "error":
                raise ProviderError("unavailable")
            case "timeout":
                await asyncio.Event().wait()
            case "invalid":
                return ProviderAnswer("", "stop", None)
        words = f"[mock] {request.messages[-1].content}".split()
        kept = words[: request.max_output_tokens]
        read = sum(len(message.content.split()) for message in request.messages)
        return ProviderAnswer(
            " ".join(kept),
            "stop" if kept == words else "length",
            None if request.model == "no-usage" else Usage(read, len(kept)),  # words stand in for tokens
        )
