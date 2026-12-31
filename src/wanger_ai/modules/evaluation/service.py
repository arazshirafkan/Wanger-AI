"""Small regression checks: the same cases against a model, with everything needed to compare two runs."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from wanger_ai.modules.gateway.api import GenerationRequest, Message, ModelGateway, ProviderError
from wanger_ai.modules.prompts.api import PromptCatalog


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Case(_Strict):
    name: str
    variables: dict[str, str]
    contains: tuple[str, ...] = ()
    excludes: tuple[str, ...] = ()
    max_characters: int | None = Field(None, ge=1)


class Dataset(_Strict):
    id: str
    prompt: str
    max_output_tokens: int = Field(512, ge=1)
    cases: tuple[Case, ...] = Field(min_length=1)


def load(path: Path) -> Dataset:
    return Dataset.model_validate(tomllib.loads(path.read_text("utf-8")))


def _problems(case: Case, text: str) -> list[str]:
    found = [f"missing: {part}" for part in case.contains if part not in text]
    found += [f"unwanted: {part}" for part in case.excludes if part in text]
    if case.max_characters is not None and len(text) > case.max_characters:
        found.append("too long")
    return found


async def evaluate(
    dataset: Dataset, model: str, version: int | None, prompts: PromptCatalog, gateway: ModelGateway
) -> dict[str, Any]:
    results = []
    used = version
    for case in dataset.cases:
        prompt = prompts.render(dataset.prompt, version, case.variables)
        used = prompt.version
        messages = (Message("system", prompt.system), Message("user", prompt.user))
        try:
            answer = (
                await gateway.generate(GenerationRequest(model, messages, dataset.max_output_tokens))
            ).answer
            problems = _problems(case, answer.text)
        except ProviderError as error:
            problems = [f"provider: {error.category}"]
        results.append({"case": case.name, "passed": not problems, "problems": problems})
    passed = sum(bool(result["passed"]) for result in results)
    return {
        "dataset": dataset.id,
        "model": model,
        "mock": gateway.describe(model).mock,
        "prompt": {"id": dataset.prompt, "version": used},
        "parameters": {"max_output_tokens": dataset.max_output_tokens},
        "pass_rate": passed / len(results),
        "results": results,
    }
