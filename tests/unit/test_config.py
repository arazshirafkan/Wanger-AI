from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from tests.conftest import settings
from wanger_ai import cli
from wanger_ai.core.config import Settings, is_loopback

HTTP = {
    "platform_mode": "http",
    "platform_url": "http://127.0.0.1:8010",
    "platform_issuer": "http://platform.test",
    "platform_client_id": "c",
    "platform_client_secret": "s",
    "platform_api_key": "k",
    "platform_webhook_secret": "w",
    "consumers": {"x": "architect"},
}


def test_required_values_are_required() -> None:
    with pytest.raises(ValidationError) as caught:
        Settings.model_validate({})
    assert {e["loc"][0] for e in caught.value.errors()} == {"environment", "database_url"}


@pytest.mark.parametrize(
    "changes",
    [
        {"environment": "production"},
        {"environment": "staging"},
        {"environment": "prod"},
        {"database_url": "sqlite:///x"},
        {"database_url": "postgresql://"},
        {"providers": ["unknown"]},
        {"default_model": "openai_compatible/x"},
        {"providers": ["mock", "openai_compatible"]},
        {
            "providers": ["mock", "openai_compatible"],
            "openai_compatible_models": ["m"],
            "openai_compatible_base_url": "https://api.example.com/v1",
        },
        {
            "providers": ["mock", "anthropic"],
            "anthropic_models": ["m"],
            "anthropic_base_url": "https://api.anthropic.com",
        },
        {"platform_mode": "http"},
        HTTP | {"consumers": {}},
        HTTP | {"platform_webhook_secret": None},
        HTTP | {"platform_url": "https://platform.example.com"},
        {"generation_credits": -1},
        {"request_max_bytes": 1},
    ],
)
def test_unsafe_or_invalid_values_stop_the_start(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        settings(**changes)


def test_local_configuration_is_accepted() -> None:
    assert settings(**HTTP).platform_mode == "http"
    assert settings().database_url.get_secret_value().startswith("postgresql+psycopg://")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://127.0.0.1:11434/v1", True),
        ("http://localhost:1", True),
        ("http://[::1]:1", True),
        ("http://127.0.0.1.example.com", False),
        ("http://localhost.example.com", False),
        ("http://127.0.0.1@example.com", False),
        ("http://user@127.0.0.1", False),
        ("ftp://127.0.0.1", False),
        ("http://169.254.169.254", False),
        ("http://0.0.0.0", False),
        ("", False),
    ],
)
def test_loopback(url: str, expected: bool) -> None:
    assert is_loopback(url) is expected


def test_command_line_names_the_problem_and_not_the_value(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("WAI_ENVIRONMENT", "test")
    monkeypatch.setenv("WAI_DATABASE_URL", "mysql://u:CANARY-SECRET@h/d")
    assert cli.main(["serve"]) == 2
    printed = capsys.readouterr().err
    assert "WAI_DATABASE_URL" in printed
    assert "CANARY" not in printed
