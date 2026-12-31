"""Typed settings from environment variables with the prefix WAI_. Nothing else reads the environment."""

from __future__ import annotations

import ipaddress
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["mock", "openai_compatible", "anthropic"]


def is_loopback(url: str) -> bool:
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme not in {"http", "https"} or parts.username or parts.password:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Settings(BaseSettings):
    # Validation errors must not print the values: they can be secrets.
    model_config = SettingsConfigDict(
        env_prefix="WAI_", extra="ignore", frozen=True, hide_input_in_errors=True
    )

    environment: Literal["development", "test", "staging", "production"]
    database_url: SecretStr
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    request_max_bytes: int = Field(262_144, ge=1_024, le=10_485_760)

    providers: tuple[ProviderName, ...] = ("mock",)
    default_model: str = "mock/text-1"
    provider_timeout_seconds: float = Field(30, gt=0, le=600)
    provider_max_concurrency: int = Field(8, ge=1, le=1_000)
    openai_compatible_base_url: str | None = None
    openai_compatible_models: tuple[str, ...] = ()
    openai_compatible_api_key: SecretStr | None = None
    anthropic_base_url: str | None = None
    anthropic_models: tuple[str, ...] = ()
    anthropic_api_key: SecretStr | None = None

    platform_mode: Literal["disabled", "mock", "http"] = "disabled"
    platform_url: str | None = None
    platform_issuer: str | None = None
    platform_client_id: str | None = None
    platform_client_secret: SecretStr | None = None
    platform_api_key: SecretStr | None = None
    platform_webhook_secret: SecretStr | None = None
    platform_timeout_seconds: float = Field(5, gt=0, le=60)
    # OAuth client id -> product name. A client that is not listed is refused.
    consumers: dict[str, str] = {}

    generation_feature: str = Field("ai.generation", pattern=r"^[a-z][a-z0-9_.]{1,79}$")
    # Credits per user generation. 0 means: not billed. The founder sets prices.
    generation_credits: int = Field(0, ge=0, le=1_000_000)
    service_requests_per_minute: int = Field(600, ge=1)
    user_requests_per_minute: int = Field(60, ge=1)

    @field_validator("database_url")
    @classmethod
    def _postgres_only(cls, value: SecretStr) -> SecretStr:
        scheme, separator, rest = value.get_secret_value().partition("://")
        if not separator or scheme not in {"postgresql", "postgres", "postgresql+psycopg"} or not rest:
            raise ValueError("must be a PostgreSQL URL")
        return SecretStr(f"postgresql+psycopg://{rest}")

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.environment in {"staging", "production"}:
            raise ValueError("v0.1 is for development and test only: see docs/SECURITY_LIMITS.md")
        self._check_providers()
        self._check_platform()
        return self

    def _check_providers(self) -> None:
        if self.default_model.partition("/")[0] not in self.providers:
            raise ValueError("WAI_DEFAULT_MODEL must belong to a provider in WAI_PROVIDERS")
        for name, url, models in (
            ("openai_compatible", self.openai_compatible_base_url, self.openai_compatible_models),
            ("anthropic", self.anthropic_base_url, self.anthropic_models),
        ):
            if name not in self.providers:
                continue
            if not url or not models:
                raise ValueError(f"provider {name} needs a base URL and at least one model")
            # The approved budget for cloud calls is zero, so a cloud address cannot be configured at all.
            if not is_loopback(url):
                raise ValueError(f"provider {name} must run on this machine: cloud calls are not approved")

    def _check_platform(self) -> None:
        if self.platform_mode != "http":
            return
        required = {
            "WAI_PLATFORM_URL": self.platform_url,
            "WAI_PLATFORM_ISSUER": self.platform_issuer,
            "WAI_PLATFORM_CLIENT_ID": self.platform_client_id,
            "WAI_PLATFORM_CLIENT_SECRET": self.platform_client_secret,
            "WAI_PLATFORM_API_KEY": self.platform_api_key,
            "WAI_CONSUMERS": self.consumers,
            # Without it, nobody would tell us that a person deleted their account.
            "WAI_PLATFORM_WEBHOOK_SECRET": self.platform_webhook_secret,
        }
        if missing := [name for name, value in required.items() if not value]:
            raise ValueError(f"platform mode http needs {', '.join(missing)}")
        if not is_loopback(self.platform_url or ""):
            raise ValueError("WAI_PLATFORM_URL must be a local Platform: no deployment is approved")
