"""One contract for both HTTP adapters, against recorded shapes. No provider was called to write them."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from wanger_ai.modules.gateway.domain import GenerationRequest, Message, ProviderAnswer, ProviderError, Usage
from wanger_ai.modules.gateway.providers.anthropic import AnthropicProvider
from wanger_ai.modules.gateway.providers.openai_compatible import OpenAICompatibleProvider

REQUEST = GenerationRequest(
    "m", (Message("system", "s"), Message("user", "u"), Message("assistant", "a"), Message("user", "v")), 9
)
Handler = Callable[[httpx.Request], httpx.Response]


def openai(text: Any = "Hi", reason: str = "stop") -> dict[str, Any]:
    return {
        "choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": reason}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 2, "total_tokens": 9},
    }


def anthropic(text: str = "Hi", reason: str = "end_turn") -> dict[str, Any]:
    return {
        "type": "message",
        "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": text}],
        "stop_reason": reason,
        "usage": {"input_tokens": 7, "output_tokens": 2},
    }


async def run(kind: str, handler: Handler) -> ProviderAnswer:
    adapter = OpenAICompatibleProvider if kind == "openai" else AnthropicProvider
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        return await adapter(http, "http://127.0.0.1:9/", ["m"], "test-key").generate(REQUEST)


async def test_openai_request_and_answer() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://127.0.0.1:9/chat/completions"
        assert request.headers["authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert (body["max_tokens"], body["stream"], len(body["messages"])) == (9, False, 4)
        return httpx.Response(200, json=openai())

    assert await run("openai", handler) == ProviderAnswer("Hi", "stop", Usage(7, 2))


async def test_anthropic_request_and_answer() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://127.0.0.1:9/v1/messages"
        assert request.headers["x-api-key"] == "test-key"
        assert request.headers["anthropic-version"] == "2026-10-21"
        body = json.loads(request.content)
        assert body["system"] == "s"
        assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
        assert body.keys() == {"model", "max_tokens", "messages", "system"}
        return httpx.Response(200, json=anthropic())

    assert await run("anthropic", handler) == ProviderAnswer("Hi", "stop", Usage(7, 2))


@pytest.mark.parametrize(
    ("kind", "body", "reason"),
    [
        ("openai", openai(reason="length"), "length"),
        ("openai", openai(None, "content_filter"), "refused"),
        ("openai", openai(reason="new"), "other"),
        ("anthropic", anthropic(reason="max_tokens"), "length"),
        ("anthropic", anthropic("", "refusal"), "refused"),
        ("anthropic", anthropic(reason="new"), "other"),
    ],
)
async def test_finish_reasons(kind: str, body: dict[str, Any], reason: str) -> None:
    assert (await run(kind, lambda _: httpx.Response(200, json=body))).finish_reason == reason


@pytest.mark.parametrize("kind", ["openai", "anthropic"])
async def test_missing_usage_stays_unknown(kind: str) -> None:
    body = openai() if kind == "openai" else anthropic()
    del body["usage"]
    assert (await run(kind, lambda _: httpx.Response(200, json=body))).usage is None


@pytest.mark.parametrize("kind", ["openai", "anthropic"])
@pytest.mark.parametrize(
    ("status", "category"),
    [
        (400, "rejected"),
        (401, "internal"),
        (402, "internal"),
        (302, "internal"),
        (404, "rejected"),
        (429, "rate_limited"),
        (500, "unavailable"),
        (504, "timeout"),
        (529, "unavailable"),
    ],
)
async def test_status_codes(kind: str, status: int, category: str) -> None:
    with pytest.raises(ProviderError) as caught:
        await run(kind, lambda _: httpx.Response(status, json={"error": "secret detail"}))
    assert caught.value.category == category


@pytest.mark.parametrize("kind", ["openai", "anthropic"])
@pytest.mark.parametrize("body", [b"not json", b"[]", b"null", b"{}", b'{"choices":[],"content":3}'])
async def test_broken_answers(kind: str, body: bytes) -> None:
    with pytest.raises(ProviderError, match="invalid_response"):
        await run(kind, lambda _: httpx.Response(200, content=body))


@pytest.mark.parametrize("kind", ["openai", "anthropic"])
async def test_endless_answer_is_cut(kind: str) -> None:
    with pytest.raises(ProviderError, match="invalid_response"):
        await run(kind, lambda _: httpx.Response(200, content=b"x" * (4 * 1024 * 1024 + 1)))


@pytest.mark.parametrize("kind", ["openai", "anthropic"])
@pytest.mark.parametrize(
    ("error", "category"), [(httpx.ReadTimeout("x"), "timeout"), (httpx.ConnectError("x"), "unavailable")]
)
async def test_connection_problems(kind: str, error: Exception, category: str) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        raise error

    with pytest.raises(ProviderError, match=category):
        await run(kind, handler)
