from __future__ import annotations

import asyncio
from typing import Any

import pytest

from wanger_ai.modules.gateway.domain import (
    GenerationRequest,
    Message,
    ProviderAnswer,
    ProviderError,
    UnknownModel,
    Usage,
)
from wanger_ai.modules.gateway.providers.mock import MockProvider
from wanger_ai.modules.gateway.service import ModelGateway


def ask(model: str, limit: int = 50) -> GenerationRequest:
    return GenerationRequest(model, (Message("system", "be kind"), Message("user", "one two three")), limit)


class Fixed:
    """A new adapter needs no change in the gateway."""

    name, mock, models = "fixed", False, ("m",)

    def __init__(self, answer: Any) -> None:
        self.answer = answer

    async def generate(self, request: GenerationRequest) -> ProviderAnswer:
        if isinstance(self.answer, Exception):
            raise self.answer
        result: ProviderAnswer = self.answer
        return result


async def test_mock_is_deterministic_and_reports_usage() -> None:
    gateway = ModelGateway([MockProvider()], 1, 4)
    first, second = [await gateway.generate(ask("mock/text-1")) for _ in range(2)]
    assert first == second
    assert first.model.mock
    assert first.answer == ProviderAnswer("[mock] one two three", "stop", Usage(5, 4))
    assert (await gateway.generate(ask("mock/text-1", 2))).answer.finish_reason == "length"
    assert (await gateway.generate(ask("mock/no-usage"))).answer.usage is None


@pytest.mark.parametrize(
    ("model", "category", "retryable"),
    [("error", "unavailable", True), ("timeout", "timeout", True), ("invalid", "invalid_response", False)],
)
async def test_mock_failures_are_normalized(model: str, category: str, retryable: bool) -> None:
    with pytest.raises(ProviderError) as caught:
        await ModelGateway([MockProvider()], 0.05, 4).generate(ask(f"mock/{model}"))
    assert (caught.value.category, caught.value.retryable) == (category, retryable)


async def test_unknown_model() -> None:
    gateway = ModelGateway([MockProvider(), Fixed(ProviderAnswer("x", "stop", None))], 1, 1)
    assert [m.id for m in gateway.models()][-1] == "fixed/m"
    for name in ("mock/none", "text-1", "fixed", ""):
        with pytest.raises(UnknownModel):
            await gateway.generate(ask(name))


@pytest.mark.parametrize(
    ("answer", "category"),
    [
        (None, "invalid_response"),
        (ProviderAnswer(3, "stop", None), "invalid_response"),  # type: ignore[arg-type]
        (ProviderAnswer("  ", "stop", None), "invalid_response"),
        (ProviderAnswer("x", "stop", Usage(-1, 1)), "invalid_response"),
        (ProviderAnswer("x", "stop", Usage("9", 1)), "invalid_response"),  # type: ignore[arg-type]
        (ProviderAnswer("", "refused", None), "refused"),
        (RuntimeError("secret detail"), "internal"),
        (ProviderError("rate_limited"), "rate_limited"),
    ],
)
async def test_bad_answers_never_pass(answer: Any, category: str) -> None:
    with pytest.raises(ProviderError) as caught:
        await ModelGateway([Fixed(answer)], 1, 1).generate(ask("fixed/m"))
    assert caught.value.category == category
    assert caught.value.__cause__ is None


async def test_too_many_calls_at_once_are_refused() -> None:
    gateway = ModelGateway([MockProvider()], 0.2, 1)
    slow = asyncio.create_task(gateway.generate(ask("mock/timeout")))
    await asyncio.sleep(0.05)
    with pytest.raises(ProviderError, match="unavailable"):
        await gateway.generate(ask("mock/text-1"))
    with pytest.raises(ProviderError, match="timeout"):
        await slow
    assert (await gateway.generate(ask("mock/text-1"))).answer.text
