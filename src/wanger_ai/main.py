"""Builds the application. The only place that knows every module."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import SecretStr
from sqlalchemy.exc import SQLAlchemyError

from wanger_ai import __version__
from wanger_ai.core import errors, migrate
from wanger_ai.core.config import Settings
from wanger_ai.core.db import Database
from wanger_ai.core.http import RequestContext
from wanger_ai.modules.access.api import Access, IdentityVerifier
from wanger_ai.modules.gateway.api import ModelGateway
from wanger_ai.modules.gateway.domain import Provider
from wanger_ai.modules.gateway.providers.anthropic import AnthropicProvider
from wanger_ai.modules.gateway.providers.mock import MockProvider
from wanger_ai.modules.gateway.providers.openai_compatible import OpenAICompatibleProvider
from wanger_ai.modules.inference.operations import Operations, erase_user
from wanger_ai.modules.inference.router import router as inference_router
from wanger_ai.modules.inference.service import GenerationService
from wanger_ai.modules.platform import webhooks
from wanger_ai.modules.platform.api import Credits
from wanger_ai.modules.platform.client import HttpCredits, HttpIdentityVerifier
from wanger_ai.modules.platform.mock import MockCredits, MockIdentityVerifier
from wanger_ai.modules.prompts.api import PromptCatalog
from wanger_ai.modules.usage.api import UsageRecorder

log = logging.getLogger(__name__)
CATALOG = Path(__file__).parent / "catalog"


def _secret(value: SecretStr | None) -> str:
    return value.get_secret_value() if value else ""


def _http(timeout: float, base_url: str = "") -> httpx.AsyncClient:
    # No proxy from the environment and no redirects: a request goes where the settings say, or nowhere.
    return httpx.AsyncClient(base_url=base_url, timeout=timeout, trust_env=False, follow_redirects=False)


@dataclass(frozen=True, slots=True)
class Services:
    settings: Settings
    database: Database
    gateway: ModelGateway
    prompts: PromptCatalog
    generation: GenerationService
    verifier: IdentityVerifier | None
    clients: tuple[httpx.AsyncClient, ...]

    @property
    def recovery_age(self) -> timedelta:
        """Longer than a healthy request can take, so that recovery never touches one."""
        settings = self.settings
        return timedelta(
            seconds=settings.provider_timeout_seconds + 4 * settings.platform_timeout_seconds + 60
        )

    async def close(self) -> None:
        for client in self.clients:
            await client.aclose()
        await self.database.close()


def _providers(settings: Settings, http: httpx.AsyncClient) -> Iterable[Provider]:
    if "mock" in settings.providers:
        yield MockProvider()
    if "openai_compatible" in settings.providers and settings.openai_compatible_base_url:
        yield OpenAICompatibleProvider(
            http,
            settings.openai_compatible_base_url,
            settings.openai_compatible_models,
            _secret(settings.openai_compatible_api_key) or None,
        )
    if "anthropic" in settings.providers and settings.anthropic_base_url:
        yield AnthropicProvider(
            http,
            settings.anthropic_base_url,
            settings.anthropic_models,
            _secret(settings.anthropic_api_key) or None,
        )


def build(settings: Settings) -> Services:
    database = Database(_secret(settings.database_url))
    providers = _http(settings.provider_timeout_seconds)
    platform = _http(settings.platform_timeout_seconds, settings.platform_url or "")
    gateway = ModelGateway(
        _providers(settings, providers), settings.provider_timeout_seconds, settings.provider_max_concurrency
    )
    gateway.describe(settings.default_model)  # a default that does not exist must stop the start
    verifier: IdentityVerifier | None = None
    credits: Credits | None = None
    if settings.platform_mode == "mock":
        log.warning("MOCK identity and credits are active: for development and test only")
        verifier, credits = MockIdentityVerifier(), MockCredits()
    elif settings.platform_mode == "http":
        verifier = HttpIdentityVerifier(
            platform,
            issuer=settings.platform_issuer or "",
            client_id=settings.platform_client_id or "",
            client_secret=_secret(settings.platform_client_secret),
            consumers=settings.consumers,
        )
        credits = HttpCredits(platform, _secret(settings.platform_api_key))
    generation = GenerationService(
        gateway,
        UsageRecorder(database),
        Operations(database),
        credits,
        feature=settings.generation_feature,
        price=settings.generation_credits,
    )
    prompts = PromptCatalog(CATALOG / "prompts")
    return Services(settings, database, gateway, prompts, generation, verifier, (providers, platform))


def create_app(services: Services) -> FastAPI:
    settings, database = services.settings, services.database
    expected = migrate.head()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await services.close()

    app = FastAPI(
        title="Wanger AI",
        version=__version__,
        lifespan=lifespan,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )
    errors.install(app)
    app.add_middleware(RequestContext, max_bytes=settings.request_max_bytes)

    @app.get("/health", tags=["Operations"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["Operations"])
    async def ready() -> JSONResponse:
        try:
            problem = None if await database.revision() == expected else "migrations"
        except (SQLAlchemyError, OSError):
            log.exception("database is not reachable")
            problem = "database"
        if problem:
            return JSONResponse({"status": "not_ready", "problem": problem}, 503)
        return JSONResponse({"status": "ready"})

    access = Access(
        services.verifier, settings.service_requests_per_minute, settings.user_requests_per_minute
    )
    app.include_router(
        inference_router(
            access, services.gateway, services.prompts, services.generation, settings.default_model
        )
    )
    if settings.platform_webhook_secret:
        app.include_router(webhooks.router(database, _secret(settings.platform_webhook_secret), [erase_user]))
    return app
