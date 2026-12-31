from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from tests.conftest import ASK, USER_1, World
from wanger_ai.modules.platform.mock import USER_1 as PERSON

SECRET = "webhook-secret-for-tests"


async def send(
    world: World, event: dict[str, Any], *, secret: str = SECRET, age: int = 0, change: bytes = b""
) -> httpx.Response:
    body = json.dumps(event).encode()
    stamp = int(time.time()) - age
    digest = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    headers = {"Wanger-Signature": f"t={stamp},v1={digest}"}
    return await world.http.post("/api/v1/platform/events", content=body + change, headers=headers)


def deleted(**changes: Any) -> dict[str, Any]:
    event = {
        "id": str(uuid.uuid4()),
        "type": "user.deleted",
        "product": "ai",
        "data": {"user_id": str(PERSON)},
    }
    return event | changes


@pytest.fixture
async def receiver(make: Callable[..., World]) -> World:
    world = make(platform_webhook_secret=SECRET)
    assert (await world.http.post("/api/v1/generations", json=ASK, headers=USER_1)).status_code == 200
    return world


async def owners(world: World) -> int:
    return len(await world.rows("SELECT 1 FROM inference.operations WHERE user_id IS NOT NULL"))


async def test_deleted_user_is_erased_once(receiver: World) -> None:
    event = deleted()
    assert (await send(receiver, event)).status_code == 204
    assert await owners(receiver) == 0
    assert (await send(receiver, event)).status_code == 204
    assert len(await receiver.rows("SELECT 1 FROM platform.received_events")) == 1


@pytest.mark.parametrize("options", [{"secret": "wrong"}, {"age": 301}, {"age": -301}, {"change": b" "}])
async def test_forged_old_or_changed_events(receiver: World, options: dict[str, Any]) -> None:
    assert (await send(receiver, deleted(), **options)).status_code == 401
    assert await owners(receiver) == 1


@pytest.mark.parametrize("header", ["", "t=1", "t=x,v1=y", "v1=" + "0" * 64])
async def test_malformed_signature(receiver: World, header: str) -> None:
    response = await receiver.http.post(
        "/api/v1/platform/events", content=b"{}", headers={"Wanger-Signature": header}
    )
    assert response.status_code == 401


async def test_other_events_change_nothing(receiver: World) -> None:
    for event in (deleted(type="user.updated"), deleted(product="architect")):
        assert (await send(receiver, event)).status_code == 204
    assert (await send(receiver, deleted(data={}))).status_code == 422
    assert await owners(receiver) == 1


async def test_no_secret_means_no_receiver(world: World) -> None:
    assert (await send(world, deleted())).status_code == 404
