from __future__ import annotations

import pytest
from sqlalchemy import text

from tests.conftest import DRIVER_URL, World
from wanger_ai.core import migrate


async def test_migrations_go_down_and_up_and_match_the_models(world: World) -> None:
    query = "SELECT nspname FROM pg_namespace WHERE nspname IN ('inference', 'platform', 'usage')"
    migrate.downgrade(DRIVER_URL, "base")
    try:
        assert await world.rows(query) == []
        assert (await world.http.get("/ready")).status_code == 503
    finally:
        migrate.upgrade(DRIVER_URL)
    assert len(await world.rows(query)) == 3
    migrate.check(DRIVER_URL)


async def test_an_error_rolls_everything_back(world: World) -> None:
    insert = "INSERT INTO platform.received_events (id, type) VALUES (gen_random_uuid(), 'x')"

    async def fail() -> None:
        async with world.services.database.transaction() as session:
            await session.execute(text(insert))
            raise RuntimeError

    with pytest.raises(RuntimeError):
        await fail()
    assert await world.rows("SELECT * FROM platform.received_events") == []
    await world.rows(insert)
    assert len(await world.rows("SELECT * FROM platform.received_events")) == 1


async def test_a_database_that_was_never_migrated_has_no_revision(world: World) -> None:
    await world.rows("ALTER TABLE public.alembic_version RENAME TO hidden")
    try:
        assert await world.services.database.revision() is None
    finally:
        await world.rows("ALTER TABLE public.hidden RENAME TO alembic_version")
