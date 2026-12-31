from __future__ import annotations

from wanger_ai.main import CATALOG
from wanger_ai.modules.evaluation.api import Dataset, evaluate
from wanger_ai.modules.gateway.api import ModelGateway
from wanger_ai.modules.gateway.providers.mock import MockProvider
from wanger_ai.modules.prompts.api import PromptCatalog


async def test_failed_checks_lower_the_pass_rate() -> None:
    dataset = Dataset.model_validate(
        {
            "id": "d",
            "prompt": "answer",
            "cases": [
                {"name": "good", "variables": {"question": "blue"}, "contains": ["blue"]},
                {
                    "name": "bad",
                    "variables": {"question": "red red"},
                    "contains": ["green"],
                    "excludes": ["red"],
                    "max_characters": 3,
                },
            ],
        }
    )
    gateway = ModelGateway([MockProvider()], 1, 1)
    report = await evaluate(dataset, "mock/text-1", 1, PromptCatalog(CATALOG / "prompts"), gateway)
    assert report["pass_rate"] == 0.5
    assert report["results"][1]["problems"] == ["missing: green", "unwanted: red", "too long"]
