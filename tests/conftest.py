"""Tests run against a real PostgreSQL and never reach another machine."""

from __future__ import annotations

import os
import socket
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import CursorResult, text

from wanger_ai.core import migrate
from wanger_ai.core.config import Settings
from wanger_ai.main import Services, build, create_app
from wanger_ai.modules.platform.mock import MockCredits

DATABASE_URL = os.environ.get(
    "WAI_TEST_DATABASE_URL", "postgresql://wanger_ai:wanger_ai@127.0.0.1:5432/wanger_ai_test"
)
DRIVER_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
A = {"Authorization": "Bearer mock-service-a"}
B = {"Authorization": "Bearer mock-service-b"}
USER_1 = {**A, "Wanger-User-Context": "mock-user-1-of-a", "Idempotency-Key": "key-00000001"}
ASK = {"messages": [{"role": "user", "content": "Hello there"}]}


def settings(**changes: Any) -> Settings:
    values = {"environment": "test", "database_url": DATABASE_URL, "platform_mode": "mock"}
    return Settings.model_validate(values | changes)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [name for name in os.environ if name.startswith("WAI_")]:
        monkeypatch.delenv(name)
    connect = socket.socket.connect

    def local_only(self: socket.socket, address: Any) -> None:
        if self.family != socket.AF_UNIX and address[0] not in {"127.0.0.1", "::1", "localhost"}:
            raise AssertionError(f"a test tried to reach {address[0]}")
        connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", local_only)


@pytest.fixture(scope="session")
def _schema() -> None:
    migrate.downgrade(DRIVER_URL, "base")
    migrate.upgrade(DRIVER_URL)


class World:
    """One running application, a client for it, and a look into its database."""

    def __init__(self, services: Services) -> None:
        self.services = services
        app = create_app(services)
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://ai.test")

    @property
    def credits(self) -> MockCredits:
        found = self.services.generation._credits
        assert isinstance(found, MockCredits)
        return found

    async def rows(self, query: str) -> list[dict[str, Any]]:
        async with self.services.database.transaction() as session:
            result = await session.execute(text(query))
            if not isinstance(result, CursorResult) or not result.returns_rows:
                return []
            return [dict(row) for row in result.mappings()]

    async def statuses(self) -> list[str]:
        rows = await self.rows("SELECT status FROM inference.operations ORDER BY created_at")
        return [row["status"] for row in rows]


@pytest.fixture
async def make(_schema: None) -> AsyncIterator[Callable[..., World]]:
    worlds: list[World] = []

    def create(**changes: Any) -> World:
        worlds.append(World(build(settings(**changes))))
        return worlds[-1]

    yield create
    cleaner = create()
    await cleaner.rows("TRUNCATE inference.operations, platform.received_events, usage.generation_records")
    for world in worlds:
        await world.http.aclose()
        await world.services.close()


@pytest.fixture
def world(make: Callable[..., World]) -> World:
    return make()


def code(response: httpx.Response) -> str:
    return str(response.json()["error"]["code"])
