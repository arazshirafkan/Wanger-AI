"""With MOCK identities: these prove our rules, not production security."""

from __future__ import annotations

import uuid
from collections.abc import Callable

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from tests.conftest import ASK, USER_1, A, B, World, code
from wanger_ai.core.errors import AppError
from wanger_ai.modules.access.api import Access, AuthorizedCall, ServiceIdentity
from wanger_ai.modules.access.service import RateLimiter
from wanger_ai.modules.platform.api import ChargeTicket

URL = "/api/v1/generations"


@pytest.mark.parametrize(
    "authorization",
    [
        None,
        "",
        "Bearer",
        "Bearer ",
        "Basic mock-service-a",
        "Bearer mock-service-wrong-audience",
        "Bearer mock-service-expired",
        "Bearer mock-service-wrong-scope",
        "Bearer mock-service-revoked",
        "Bearer mock-service-z",
        "Bearer mock-user-1-of-a",
        "Bearer " + "x" * 9_000,
    ],
)
async def test_bad_service_identity(world: World, authorization: str | None) -> None:
    headers = {} if authorization is None else {"Authorization": authorization}
    response = await world.http.post(URL, json=ASK, headers=headers)
    assert (response.status_code, code(response)) == (401, "unauthenticated")


@pytest.mark.parametrize(
    "context",
    [
        "",
        "mock-user-expired",
        "mock-user-wrong-audience",
        "mock-user-wrong-scope",
        "mock-user-revoked",
        "mock-user-1-of-b",  # bound to another service
        "mock-user-9-of-a",
        "mock-service-a",
        "123456789",  # a Telegram id
        "00000000-0000-4000-8000-000000000001",
    ],
)
async def test_bad_user_context_never_becomes_service_only(world: World, context: str) -> None:
    response = await world.http.post(URL, json=ASK, headers={**USER_1, "Wanger-User-Context": context})
    assert response.status_code == 401
    assert await world.rows("SELECT 1 FROM usage.generation_records") == []


async def test_repeated_headers_are_refused(world: World) -> None:
    twice = [("Authorization", "Bearer mock-service-a"), ("Authorization", "Bearer mock-service-b")]
    assert (await world.http.post(URL, json=ASK, headers=twice)).status_code == 401


async def test_without_a_verifier_everything_is_refused(make: Callable[..., World]) -> None:
    world = make(platform_mode="disabled")
    for method, path in (("GET", "/api/v1/models"), ("POST", URL), ("GET", f"{URL}/{uuid.uuid4()}")):
        response = await world.http.request(method, path, headers=USER_1, json=ASK)
        assert response.status_code == 401


@pytest.mark.parametrize("field", ["user_id", "telegram_user_id", "user", "credits"])
async def test_a_person_cannot_be_named_in_the_body(world: World, field: str) -> None:
    response = await world.http.post(URL, json={**ASK, field: "CANARY"}, headers=A)
    assert (response.status_code, code(response)) == (422, "validation_failed")
    assert field not in response.text.replace("user_context", "")
    assert "CANARY" not in response.text


async def test_operations_are_visible_to_their_owner_only(world: World) -> None:
    created = (await world.http.post(URL, json=ASK, headers=USER_1)).json()
    path = f"{URL}/{created['id']}"
    assert (await world.http.get(path, headers=USER_1)).json() == {"id": created["id"], "status": "succeeded"}
    others = [
        {**A, "Wanger-User-Context": "mock-user-2-of-a"},
        {**B, "Wanger-User-Context": "mock-user-1-of-b"},  # the same person through another product
        A,
    ]
    for headers in others:
        assert (await world.http.get(path, headers=headers)).status_code == 404


def test_authorized_calls_and_tickets_cannot_be_made_by_hand() -> None:
    service = ServiceIdentity("c", "p", "t")
    with pytest.raises(TypeError):
        AuthorizedCall(service, None, object())
    with pytest.raises(TypeError):
        ChargeTicket.issue(uuid.uuid4(), uuid.uuid4(), "ai.x", 1)  # type: ignore[arg-type]


async def test_a_ticket_needs_a_user(world: World) -> None:
    access = Access(world.services.verifier, 10, 10)
    call = await access.authorize(["Bearer mock-service-a"], [])
    with pytest.raises(TypeError):
        ChargeTicket.issue(call, uuid.uuid4(), "ai.x", 1)


@pytest.mark.parametrize(("service", "user"), [(1, 9), (9, 1)])
async def test_rate_limits(
    make: Callable[..., World], monkeypatch: pytest.MonkeyPatch, service: int, user: int
) -> None:
    monkeypatch.setattr(RateLimiter.__init__, "__defaults__", (lambda: 0.0,))  # one endless minute
    world = make(service_requests_per_minute=service, user_requests_per_minute=user)
    assert (await world.http.get("/api/v1/models", headers=USER_1)).status_code == 200
    response = await world.http.get("/api/v1/models", headers=USER_1)
    assert (response.status_code, code(response)) == (429, "rate_limited")
    assert (await world.http.get("/api/v1/models", headers=B)).status_code == 200


async def test_an_unreachable_platform_refuses_everybody(make: Callable[..., World]) -> None:
    world = make(
        platform_mode="http",
        platform_url="http://127.0.0.1:1",
        platform_issuer="http://platform.test",
        platform_client_id="c",
        platform_client_secret="s",
        platform_api_key="k",
        platform_webhook_secret="w",
        consumers={"x": "architect"},
    )
    key = ec.generate_private_key(ec.SECP256R1())
    token = jwt.encode({}, key, algorithm="ES256", headers={"typ": "at+jwt", "kid": "k"})
    response = await world.http.get("/api/v1/models", headers={"Authorization": f"Bearer {token}"})
    assert (response.status_code, code(response)) == (503, "identity_unavailable")


def test_rate_limiter_counts_per_key_and_minute() -> None:
    now = [0.0]
    limiter = RateLimiter(lambda: now[0])
    limiter.hit("a", 1)
    limiter.hit("b", 1)
    with pytest.raises(AppError):
        limiter.hit("a", 1)
    now[0] = 60
    limiter.hit("a", 1)
