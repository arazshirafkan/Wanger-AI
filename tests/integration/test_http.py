from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable

import pytest

from tests.conftest import ASK, A, World, code
from wanger_ai.modules.gateway.service import ModelGateway


async def test_health_needs_no_database(make: Callable[..., World]) -> None:
    down = make(database_url="postgresql://nobody:CANARY@127.0.0.1:1/none")
    assert (await down.http.get("/health")).json() == {"status": "ok"}
    ready = await down.http.get("/ready")
    assert (ready.status_code, ready.json()) == (503, {"status": "not_ready", "problem": "database"})


async def test_ready_needs_the_expected_migration(world: World) -> None:
    assert (await world.http.get("/ready")).json() == {"status": "ready"}
    await world.rows("UPDATE public.alembic_version SET version_num = 'old'")
    try:
        response = await world.http.get("/ready")
    finally:
        await world.rows("UPDATE public.alembic_version SET version_num = '0001'")
    assert (response.status_code, response.json()["problem"]) == (503, "migrations")


async def test_ids(world: World) -> None:
    given = {"X-Correlation-ID": "trace-12345678", "X-Request-ID": "mine-0000001"}
    response = await world.http.get("/nothing", headers=given)
    own = response.headers["x-request-id"]
    assert own != "mine-0000001"
    assert response.headers["x-correlation-id"] == "trace-12345678"
    assert response.json()["error"] == {"code": "not_found", "message": "not found", "request_id": own}
    replaced = await world.http.get("/health", headers={"X-Correlation-ID": "bad id\\n"})
    assert replaced.headers["x-correlation-id"] == replaced.headers["x-request-id"]


async def test_parallel_requests_keep_their_ids(world: World) -> None:
    async def one(number: int) -> None:
        mine = f"parallel-{number:04}"
        response = await world.http.post(
            "/api/v1/generations", json=ASK, headers={**A, "X-Correlation-ID": mine}
        )
        assert response.headers["x-correlation-id"] == mine

    await asyncio.gather(*(one(n) for n in range(6)))
    rows = await world.rows("SELECT request_id, correlation_id FROM usage.generation_records")
    assert len({row["request_id"] for row in rows}) == 6
    assert {row["correlation_id"] for row in rows} == {f"parallel-{n:04}" for n in range(6)}


async def test_method_and_json_errors(world: World) -> None:
    assert code(await world.http.delete("/health")) == "method_not_allowed"
    broken = await world.http.post("/api/v1/generations", content=b"{", headers=A)
    assert (broken.status_code, code(broken)) == (422, "validation_failed")


async def test_size_limit_counts_real_bytes(make: Callable[..., World]) -> None:
    world = make(request_max_bytes=2_000)

    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(5):
            yield b"x" * 500

    for headers in (A, {**A, "Content-Length": "10"}):
        response = await world.http.post("/api/v1/generations", content=chunks(), headers=headers)
        assert (response.status_code, code(response)) == (413, "request_too_large")


async def test_unexpected_error_is_hidden(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_: ModelGateway) -> None:
        raise RuntimeError("CANARY")

    monkeypatch.setattr(ModelGateway, "models", broken)
    response = await world.http.get("/api/v1/models", headers=A)
    assert (response.status_code, code(response)) == (500, "internal_error")
    assert "CANARY" not in response.text
    assert response.headers["x-request-id"] == response.json()["error"]["request_id"]


async def test_local_providers_are_built_from_settings(make: Callable[..., World]) -> None:
    world = make(
        providers=["mock", "openai_compatible", "anthropic"],
        openai_compatible_base_url="http://127.0.0.1:1/v1",
        openai_compatible_models=["local"],
        anthropic_base_url="http://127.0.0.1:1",
        anthropic_models=["stand-in"],
    )
    models = (await world.http.get("/api/v1/models", headers=A)).json()["models"]
    real = [model["id"] for model in models if not model["mock"]]
    assert real == ["openai_compatible/local", "anthropic/stand-in"]
    for model in real:
        response = await world.http.post("/api/v1/generations", json=ASK | {"model": model}, headers=A)
        assert (response.status_code, code(response)) == (503, "provider_unavailable")


async def test_application_closes_its_connections(world: World) -> None:
    from wanger_ai.main import create_app

    app = create_app(world.services)
    async with app.router.lifespan_context(app):
        pass
    assert all(client.is_closed for client in world.services.clients)
