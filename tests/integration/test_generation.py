from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest

from tests.conftest import ASK, USER_1, A, World, code
from wanger_ai.modules.platform.api import ChargeTicket, CreditRefused

URL = "/api/v1/generations"
NOW = timedelta(0)


async def test_models(world: World) -> None:
    body = (await world.http.get("/api/v1/models", headers=A)).json()
    assert body["default"] == "mock/text-1"
    assert all(model["mock"] for model in body["models"])


async def test_service_only_generation(world: World) -> None:
    body = (await world.http.post(URL, json=ASK, headers=A)).json()
    assert body.pop("id")
    assert body == {
        "model": {"id": "mock/text-1", "provider": "mock", "mock": True},
        "text": "[mock] Hello there",
        "finish_reason": "stop",
        "usage": {"input_tokens": 2, "output_tokens": 3},
        "prompt": None,
        "credits_charged": 0,
    }
    [row] = await world.rows("SELECT * FROM usage.generation_records")
    assert (row["status"], row["input_tokens"], row["client_id"]) == ("succeeded", 2, "mock-client-a")
    assert await world.statuses() == []


async def test_prompt_versions_are_recorded(world: World) -> None:
    prompt: dict[str, Any] = {"id": "summarize", "version": 1, "variables": {"text": "T"}}
    body = (await world.http.post(URL, json={"prompt": prompt}, headers=A)).json()
    assert body["prompt"] == {"id": "summarize", "version": 1}
    [row] = await world.rows("SELECT prompt_id, prompt_version FROM usage.generation_records")
    assert row == {"prompt_id": "summarize", "prompt_version": 1}
    for change, expected in (
        ({"version": 9}, "unknown_prompt"),
        ({"id": "none"}, "unknown_prompt"),
        ({"variables": {}}, "wrong_variables"),
    ):
        assert code(await world.http.post(URL, json={"prompt": prompt | change}, headers=A)) == expected


async def test_missing_usage_is_null(world: World) -> None:
    body = (await world.http.post(URL, json=ASK | {"model": "mock/no-usage"}, headers=A)).json()
    assert body["usage"] is None
    [row] = await world.rows("SELECT input_tokens, output_tokens FROM usage.generation_records")
    assert row == {"input_tokens": None, "output_tokens": None}


@pytest.mark.parametrize(
    "body",
    [
        {},
        ASK | {"prompt": {"id": "answer", "variables": {"question": "q"}}},
        {"messages": []},
        {"messages": [{"role": "assistant", "content": "x"}]},
        {"messages": [{"role": "user", "content": ""}]},
        ASK | {"max_output_tokens": 0},
    ],
)
async def test_invalid_input(world: World, body: dict[str, Any]) -> None:
    assert code(await world.http.post(URL, json=body, headers=A)) == "validation_failed"


@pytest.mark.parametrize(
    ("model", "status", "expected", "retryable"),
    [
        ("error", 503, "provider_unavailable", True),
        ("timeout", 504, "provider_timeout", True),
        ("invalid", 502, "provider_invalid_response", False),
    ],
)
async def test_provider_failures(
    make: Callable[..., World], model: str, status: int, expected: str, retryable: bool
) -> None:
    world = make(provider_timeout_seconds=0.05, generation_credits=3)
    response = await world.http.post(URL, json=ASK | {"model": f"mock/{model}"}, headers=USER_1)
    assert (response.status_code, code(response)) == (status, expected)
    assert response.json()["error"]["details"] == {"retryable": retryable}
    [row] = await world.rows("SELECT status, error_category, input_tokens FROM usage.generation_records")
    assert row == {
        "status": "failed",
        "error_category": expected.removeprefix("provider_"),
        "input_tokens": None,
    }
    assert await world.statuses() == ["refunded"]
    assert len(world.credits.transactions) == 2  # one consumption, one refund


async def test_unknown_model_charges_nothing(make: Callable[..., World]) -> None:
    world = make(generation_credits=3)
    response = await world.http.post(URL, json=ASK | {"model": "mock/none"}, headers=USER_1)
    assert (response.status_code, code(response)) == (404, "unknown_model")
    assert world.credits.transactions == {}


async def test_lost_usage_record_keeps_the_answer(world: World) -> None:
    await world.rows("ALTER TABLE usage.generation_records RENAME TO hidden")
    try:
        assert (await world.http.post(URL, json=ASK, headers=A)).status_code == 200
    finally:
        await world.rows("ALTER TABLE usage.hidden RENAME TO generation_records")


async def test_user_operation_without_a_price(world: World) -> None:
    without_key = {k: v for k, v in USER_1.items() if k != "Idempotency-Key"}
    assert code(await world.http.post(URL, json=ASK, headers=without_key)) == "idempotency_key_required"
    assert (await world.http.post(URL, json=ASK, headers=USER_1)).json()["credits_charged"] == 0
    failed = {**USER_1, "Idempotency-Key": "key-00000002"}
    await world.http.post(URL, json=ASK | {"model": "mock/error"}, headers=failed)
    assert await world.statuses() == ["succeeded", "failed"]
    assert world.credits.transactions == {}


async def test_billed_operation(make: Callable[..., World]) -> None:
    world = make(generation_credits=3)
    refused = await world.http.post(URL, json=ASK, headers=A)
    assert (refused.status_code, code(refused)) == (403, "user_context_required")
    body = (await world.http.post(URL, json=ASK, headers=USER_1)).json()
    assert body["credits_charged"] == 3
    [row] = await world.rows("SELECT * FROM inference.operations")
    assert row["status"] == "succeeded"
    assert row["consume_transaction_id"].startswith("mock_")
    assert list(world.credits.transactions) == [f"ai:{body['id']}:consume"]


async def test_the_same_key_never_runs_twice(make: Callable[..., World]) -> None:
    world = make(generation_credits=3)
    answers = await asyncio.gather(*(world.http.post(URL, json=ASK, headers=USER_1) for _ in range(5)))
    assert sorted(a.status_code for a in answers) == [200, 409, 409, 409, 409]
    assert len(world.credits.transactions) == 1
    assert len(await world.rows("SELECT 1 FROM usage.generation_records")) == 1
    again = await world.http.post(URL, json=ASK, headers=USER_1)
    assert again.json()["error"]["details"]["status"] == "succeeded"
    other = {"messages": [{"role": "user", "content": "something else"}]}
    assert code(await world.http.post(URL, json=other, headers=USER_1)) == "idempotency_key_reused"
    second_person = {**USER_1, "Wanger-User-Context": "mock-user-2-of-a"}
    assert (await world.http.post(URL, json=ASK, headers=second_person)).status_code == 200


@pytest.mark.parametrize(
    ("refusal", "status", "expected"),
    [("insufficient_credits", 402, "insufficient_credits"), ("not_found", 403, "not_entitled")],
)
async def test_refused_credits_stop_the_model(
    make: Callable[..., World], refusal: str, status: int, expected: str
) -> None:
    world = make(generation_credits=3)
    world.credits.refused = refusal
    response = await world.http.post(URL, json=ASK, headers=USER_1)
    assert (response.status_code, code(response)) == (status, expected)
    assert await world.statuses() == ["rejected"]
    assert await world.rows("SELECT 1 FROM usage.generation_records") == []


async def test_outage_before_charging(make: Callable[..., World]) -> None:
    world = make(generation_credits=3)
    world.credits.faults = ["check"]
    assert code(await world.http.post(URL, json=ASK, headers=USER_1)) == "billing_unavailable"
    assert await world.statuses() == ["rejected"]


@pytest.mark.parametrize("fault", ["consume", "consume_answer"])
async def test_lost_consumption_is_given_back(make: Callable[..., World], fault: str) -> None:
    """Whether the charge happened or only its answer was lost: in the end nothing stays charged."""
    world = make(generation_credits=3)
    world.credits.faults = [fault]
    assert (await world.http.post(URL, json=ASK, headers=USER_1)).status_code == 503
    assert await world.statuses() == ["charging"]
    assert await world.rows("SELECT 1 FROM usage.generation_records") == []
    service = world.services.generation
    assert await service.recover(world.services.recovery_age) == 0  # too young to touch
    world.credits.faults = ["consume"]
    assert await service.recover(NOW) == 0  # still no answer
    assert await service.recover(NOW) == 1
    assert await world.statuses() == ["refunded"]
    assert [key.rsplit(":", 1)[1] for key in world.credits.transactions] == ["consume", "refund"]
    assert await service.recover(NOW) == 0


async def test_open_refund_is_repeated(make: Callable[..., World]) -> None:
    world = make(generation_credits=3)
    world.credits.faults = ["refund"]
    await world.http.post(URL, json=ASK | {"model": "mock/error"}, headers=USER_1)
    assert await world.statuses() == ["refund_pending"]
    assert await world.services.generation.recover(NOW) == 1
    assert await world.statuses() == ["refunded"]


@pytest.mark.parametrize(
    ("price", "state", "erased", "end"),
    [
        (3, "running", False, "refunded"),
        (3, "charging", True, "failed"),
        (0, "running", False, "failed"),
    ],
)
async def test_recovery_after_a_crash(
    make: Callable[..., World], price: int, state: str, erased: bool, end: str
) -> None:
    world = make(generation_credits=price)
    assert (await world.http.post(URL, json=ASK, headers=USER_1)).status_code == 200
    person = ", user_id = NULL" if erased else ""
    await world.rows(f"UPDATE inference.operations SET status = '{state}'{person}")  # noqa: S608
    assert await world.services.generation.recover(NOW) == 1
    assert await world.statuses() == [end]
    assert len(await world.rows("SELECT 1 FROM usage.generation_records")) == 1  # no second model call


@pytest.mark.parametrize(
    ("refusal", "settled", "end"),
    [("insufficient_credits", 1, "rejected"), ("not_found", 0, "charging"), ("missing", 0, "charging")],
)
async def test_recovery_when_the_platform_refuses(
    make: Callable[..., World], refusal: str, settled: int, end: str
) -> None:
    """Only `insufficient_credits` proves that nothing was charged. A blocked person may have been charged."""
    world = make(generation_credits=3)
    world.credits.faults = ["consume"]
    await world.http.post(URL, json=ASK, headers=USER_1)
    [before] = await world.rows("SELECT updated_at FROM inference.operations")

    async def refuse(_: ChargeTicket) -> str:
        raise CreditRefused(refusal)

    world.credits.consume = refuse  # type: ignore[assignment]
    assert await world.services.generation.recover(NOW) == settled
    assert await world.statuses() == [end]
    [after] = await world.rows("SELECT updated_at FROM inference.operations")
    assert after["updated_at"] > before["updated_at"]  # others get their turn


async def test_an_answer_after_settlement_is_not_delivered(make: Callable[..., World]) -> None:
    """Recovery and a very slow request meet: the person gets the credits back or the text, never both."""
    world = make(generation_credits=3, provider_timeout_seconds=5)
    gateway = world.services.gateway
    original, reached, go = gateway.generate, asyncio.Event(), asyncio.Event()

    async def slow(request: Any) -> Any:
        reached.set()
        await go.wait()
        return await original(request)

    gateway.generate = slow  # type: ignore[method-assign]
    task = asyncio.create_task(world.http.post(URL, json=ASK, headers=USER_1))
    await reached.wait()
    assert await world.services.generation.recover(NOW) == 1
    go.set()
    assert code(await task) == "operation_expired"
    assert await world.statuses() == ["refunded"]
