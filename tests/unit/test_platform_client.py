"""The Platform adapter against a stand-in that signs real tokens. A stand-in is not the real Platform."""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from wanger_ai.modules.access.api import VerificationFailed, VerificationUnavailable
from wanger_ai.modules.platform.client import HttpCredits, HttpIdentityVerifier
from wanger_ai.modules.platform.domain import ChargeTicket, CreditRefused, PlatformUnavailable

ISSUER = "http://platform.test"
USER = "00000000-0000-4000-8000-0000000000aa"
TICKET = ChargeTicket(uuid.uuid4(), uuid.UUID(USER), "ai.generation", 3)


class Platform:
    def __init__(self) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.active: Any = True
        self.status = 200
        self.fetches = 0
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(self.answer), base_url=ISSUER)
        self.verifier = HttpIdentityVerifier(
            self.http, issuer=ISSUER, client_id="ai", client_secret="s", consumers={"c1": "architect"}
        )

    def answer(self, request: httpx.Request) -> httpx.Response:
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"code": "x"}})
        if request.url.path == "/.well-known/jwks.json":
            self.fetches += 1
            jwk = jwt.algorithms.ECAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
            return httpx.Response(200, json={"keys": [{**jwk, "kid": "k1", "alg": "ES256"}]})
        token = dict(httpx.QueryParams(request.content.decode()))["token"]
        claims = jwt.decode(token, options={"verify_signature": False})
        return httpx.Response(200, json={"active": self.active, "jti": claims["jti"]})

    def token(
        self, *, user: bool, headers: dict[str, Any] | None = None, key: Any = None, **claims: Any
    ) -> str:
        now = int(time.time())
        body: dict[str, Any] = {
            "iss": ISSUER,
            "iat": now,
            "exp": now + 600,
            "jti": uuid.uuid4().hex,
            "client_id": "c1",
            "product": "ai",
            "sub": USER if user else "c1",
            "aud": ["wanger-platform", "product:ai"] if user else ["wanger-platform"],
        }
        body |= ({"sid": "s1"} if user else {}) | claims
        body = {name: value for name, value in body.items() if value is not None}
        head = {"kid": "k1", "typ": "at+jwt"} | (headers or {})
        return jwt.encode(body, key or self.key, algorithm="ES256", headers=head)


@pytest.fixture
def platform() -> Platform:
    return Platform()


async def test_valid_tokens(platform: Platform) -> None:
    service = await platform.verifier.verify_service(platform.token(user=False))
    user = await platform.verifier.verify_user(platform.token(user=True))
    assert (service.client_id, service.product) == ("c1", "architect")
    assert (str(user.user_id), user.client_id) == (USER, "c1")
    assert platform.fetches == 1


OTHER = ec.generate_private_key(ec.SECP256R1())


@pytest.mark.parametrize(
    "changes",
    [
        {"iss": "http://evil.test"},
        {"aud": ["product:architect"]},
        {"exp": 1},
        {"exp": None},
        {"jti": None},
        {"client_id": "stranger"},
        {"client_id": None},
        {"product": "architect"},
        {"headers": {"typ": "JWT"}},
        {"headers": {"kid": "unknown"}},
        {"key": OTHER},
        {"iat": int(time.time()) + 3_600},
    ],
)
@pytest.mark.parametrize("user", [True, False])
async def test_wrong_tokens(platform: Platform, user: bool, changes: dict[str, Any]) -> None:
    verify = platform.verifier.verify_user if user else platform.verifier.verify_service
    with pytest.raises(VerificationFailed):
        await verify(platform.token(user=user, **changes))


async def test_kinds_are_not_interchangeable(platform: Platform) -> None:
    with pytest.raises(VerificationFailed, match="user_token_as_service"):
        await platform.verifier.verify_service(platform.token(user=True))
    with pytest.raises(VerificationFailed):
        await platform.verifier.verify_user(platform.token(user=False))
    with pytest.raises(VerificationFailed, match="service_token_as_user"):
        await platform.verifier.verify_user(platform.token(user=False, aud=["product:ai"]))
    with pytest.raises(VerificationFailed, match="subject_is_not_a_user"):
        await platform.verifier.verify_user(platform.token(user=True, sub="telegram:7"))


async def test_each_kind_needs_its_own_audience(platform: Platform) -> None:
    """A person's token for another product also has `wanger-platform`; that must not be enough."""
    with pytest.raises(VerificationFailed, match="InvalidAudienceError"):
        await platform.verifier.verify_user(platform.token(user=True, aud=["wanger-platform"]))
    with pytest.raises(VerificationFailed, match="InvalidAudienceError"):
        await platform.verifier.verify_service(platform.token(user=False, aud=["product:ai"]))


async def test_other_algorithms_and_garbage(platform: Platform) -> None:
    unsigned = jwt.encode({"sub": USER}, "", algorithm="none", headers={"typ": "at+jwt", "kid": "k1"})
    shared = jwt.encode({"sub": USER}, "x" * 32, algorithm="HS256", headers={"typ": "at+jwt", "kid": "k1"})
    for token in (unsigned, shared, "garbage", "a.b.c"):
        with pytest.raises(VerificationFailed):
            await platform.verifier.verify_user(token)


@pytest.mark.parametrize("active", [False, None, "true", 1])
async def test_only_a_clear_yes_counts(platform: Platform, active: Any) -> None:
    platform.active = active
    with pytest.raises(VerificationFailed, match="revoked"):
        await platform.verifier.verify_service(platform.token(user=False))


async def test_outage_refuses(platform: Platform) -> None:
    good = platform.token(user=False)
    platform.status = 500
    with pytest.raises(VerificationUnavailable):
        await platform.verifier.verify_service(good)  # no keys
    platform.status = 200
    await platform.verifier.verify_service(good)
    platform.status = 401
    with pytest.raises(VerificationUnavailable):
        await platform.verifier.verify_service(good)  # no introspection


async def test_no_connection_refuses() -> None:
    def down(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("x")

    http = httpx.AsyncClient(transport=httpx.MockTransport(down), base_url=ISSUER)
    with pytest.raises(PlatformUnavailable):
        await HttpCredits(http, "key").consume(TICKET)
    verifier = HttpIdentityVerifier(http, issuer=ISSUER, client_id="ai", client_secret="s", consumers={})
    with pytest.raises(VerificationUnavailable):
        await verifier.verify_service(Platform().token(user=False))


async def test_a_trickling_answer_is_cut() -> None:
    async def slow(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json={})

    http = httpx.AsyncClient(transport=httpx.MockTransport(slow), base_url=ISSUER, timeout=0.05)
    with pytest.raises(PlatformUnavailable):
        await HttpCredits(http, "key").consume(TICKET)


async def test_unknown_keys_do_not_cause_a_flood(platform: Platform) -> None:
    for _ in range(5):
        with pytest.raises(VerificationFailed):
            await platform.verifier.verify_service(platform.token(user=False, headers={"kid": "x"}))
    assert platform.fetches == 1


def credits(status: int, body: Any, seen: list[httpx.Request] | None = None) -> HttpCredits:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=body)

    return HttpCredits(httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=ISSUER), "key")


async def test_credit_requests_follow_the_contract() -> None:
    seen: list[httpx.Request] = []
    port = credits(200, {"transaction_id": USER, "amount": 3, "balance": 9, "allowed": True}, seen)
    await port.check(TICKET)
    assert await port.consume(TICKET) == USER
    assert await port.refund(TICKET.operation_id, USER) == USER
    assert [r.url.path for r in seen] == [
        "/v1/entitlements/check",
        "/v1/credits/consume",
        "/v1/credits/refund",
    ]
    assert f"ai:{TICKET.operation_id}:consume".encode() in seen[1].content
    assert f"ai:{TICKET.operation_id}:refund".encode() in seen[2].content
    assert all(r.headers["authorization"] == "Bearer key" for r in seen)


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (402, {"error": {"code": "insufficient_credits"}}, CreditRefused),
        (404, {"error": {"code": "not_found"}}, CreditRefused),
        (403, {"error": {"code": "product_access_blocked"}}, CreditRefused),
        (403, {"error": {"code": "missing_scope"}}, PlatformUnavailable),
        (401, {}, PlatformUnavailable),
        (429, {}, PlatformUnavailable),
        (500, {}, PlatformUnavailable),
        (200, {"transaction_id": "?"}, PlatformUnavailable),
        (200, [], PlatformUnavailable),
        (422, "text", CreditRefused),
    ],
)
async def test_credit_failures(status: int, body: Any, expected: type[Exception]) -> None:
    with pytest.raises(expected):
        await credits(status, body).consume(TICKET)


@pytest.mark.parametrize("allowed", [False, None, "yes"])
async def test_entitlement_needs_a_clear_yes(allowed: Any) -> None:
    with pytest.raises(CreditRefused, match="not_entitled"):
        await credits(200, {"allowed": allowed}).check(TICKET)
