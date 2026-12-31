from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from dataclasses import replace

from wanger_ai.modules.gateway.domain import (
    GenerationRequest,
    GenerationResult,
    ModelInfo,
    Provider,
    ProviderAnswer,
    ProviderError,
    UnknownModel,
    Usage,
)

log = logging.getLogger(__name__)


def _valid(answer: object) -> bool:
    if not isinstance(answer, ProviderAnswer) or not isinstance(answer.text, str):
        return False
    counts = (
        (answer.usage.input_tokens, answer.usage.output_tokens) if isinstance(answer.usage, Usage) else ()
    )
    if any(c is not None and (not isinstance(c, int) or isinstance(c, bool) or c < 0) for c in counts):
        return False
    return bool(answer.text.strip()) or answer.finish_reason in {"length", "refused"}


class ModelGateway:
    """Models are named `<provider>/<model>`. Only models of configured adapters exist."""

    def __init__(self, providers: Iterable[Provider], timeout: float, max_concurrency: int) -> None:
        self._timeout = timeout
        self._slots = asyncio.Semaphore(max_concurrency)
        self._models: dict[str, tuple[Provider, str]] = {}
        for provider in providers:
            for name in provider.models:
                self._models[f"{provider.name}/{name}"] = provider, name

    def models(self) -> list[ModelInfo]:
        return [self.describe(model) for model in self._models]

    def describe(self, model: str) -> ModelInfo:
        if model not in self._models:
            raise UnknownModel
        provider, _ = self._models[model]
        return ModelInfo(model, provider.name, provider.mock)

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        info = self.describe(request.model)
        provider, name = self._models[request.model]
        if self._slots.locked():
            raise ProviderError("unavailable")  # refuse now rather than queue without a limit
        try:
            async with self._slots, asyncio.timeout(self._timeout):
                answer = await provider.generate(replace(request, model=name))
        except ProviderError:
            raise
        except TimeoutError:
            raise ProviderError("timeout") from None
        except Exception:
            log.exception("provider adapter failed", extra={"provider": info.provider, "model": info.id})
            raise ProviderError("internal") from None
        if not _valid(answer):
            raise ProviderError("invalid_response")
        if answer.finish_reason == "refused" and not answer.text.strip():
            raise ProviderError("refused")
        return GenerationResult(info, answer)
