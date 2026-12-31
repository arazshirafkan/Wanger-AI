"""Our own language for models. Nothing here knows a provider's format."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]
FinishReason = Literal["stop", "length", "refused", "other"]
ErrorCategory = Literal[
    "timeout", "rate_limited", "unavailable", "rejected", "refused", "invalid_response", "internal"
]


@dataclass(frozen=True, slots=True)
class Message:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class GenerationRequest:
    model: str
    messages: tuple[Message, ...]
    max_output_tokens: int


@dataclass(frozen=True, slots=True)
class Usage:
    """Only what the provider reported. An unknown count is None, never an estimate."""

    input_tokens: int | None
    output_tokens: int | None


@dataclass(frozen=True, slots=True)
class ProviderAnswer:
    text: str
    finish_reason: FinishReason
    usage: Usage | None


@dataclass(frozen=True, slots=True)
class ModelInfo:
    id: str
    provider: str
    mock: bool


@dataclass(frozen=True, slots=True)
class GenerationResult:
    model: ModelInfo
    answer: ProviderAnswer


class ProviderError(Exception):
    def __init__(self, category: ErrorCategory) -> None:
        super().__init__(category)
        self.category = category

    @property
    def retryable(self) -> bool:
        """Whether the caller may try again. The gateway itself never does: a repeat can cost twice."""
        return self.category in {"timeout", "rate_limited", "unavailable"}


class UnknownModel(Exception):
    pass


class Provider(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def mock(self) -> bool: ...

    @property
    def models(self) -> tuple[str, ...]: ...

    async def generate(self, request: GenerationRequest) -> ProviderAnswer:
        """`request.model` is the provider's own name. Raises ProviderError."""
