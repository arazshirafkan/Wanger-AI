"""The only code that talks to Wanger Platform. Paths and fields follow the pinned contract."""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

import httpx
import jwt

from wanger_ai.modules.access.api import (
    ServiceIdentity,
    UserContext,
    VerificationFailed,
    VerificationUnavailable,
)
from wanger_ai.modules.platform.domain import ChargeTicket, CreditRefused, PlatformUnavailable, refund_key

PRODUCT = "ai"
_SERVICE_AUDIENCE = "wanger-platform"
_USER_AUDIENCE = f"product:{PRODUCT}"
_REQUIRED = ["iss", "aud", "exp", "iat", "jti", "sub", "client_id", "product"]
_KEYS_SECONDS, _KEYS_RETRY_SECONDS = 600, 30


async def _request(http: httpx.AsyncClient, method: str, path: str, **options: Any) -> tuple[int, Any]:
    try:
        # httpx limits each step; this limits the whole request, so that a slow trickle cannot hold it open.
        async with asyncio.timeout(http.timeout.read):
            response = await http.request(method, path, **options)
        return response.status_code, response.json()
    except (httpx.HTTPError, TimeoutError, ValueError):  # no answer, or one that is not JSON
        raise PlatformUnavailable from None


class HttpIdentityVerifier:
    """Checks the token itself, then asks the Platform whether it still counts (RFC 7662)."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        issuer: str,
        client_id: str,
        client_secret: str,
        consumers: dict[str, str],
    ) -> None:
        self._http, self._issuer, self._consumers = http, issuer, consumers
        self._credentials = {"client_id": client_id, "client_secret": client_secret}
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched = float("-inf")
        self._lock = asyncio.Lock()

    async def verify_service(self, token: str) -> ServiceIdentity:
        claims = await self._claims(token, _SERVICE_AUDIENCE)
        if "sid" in claims:
            raise VerificationFailed("user_token_as_service")
        await self._still_active(token, claims)
        client = claims["client_id"]
        return ServiceIdentity(client, self._consumers[client], claims["jti"])

    async def verify_user(self, token: str) -> UserContext:
        claims = await self._claims(token, _USER_AUDIENCE)
        if "sid" not in claims:
            raise VerificationFailed("service_token_as_user")
        try:
            user_id = uuid.UUID(claims["sub"])
        except ValueError:
            raise VerificationFailed("subject_is_not_a_user") from None
        await self._still_active(token, claims)
        return UserContext(user_id, claims["client_id"], claims["jti"])

    async def _claims(self, token: str, audience: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
            if header.get("typ") != "at+jwt" or header.get("alg") != "ES256":
                raise VerificationFailed("wrong_token_type")
            key = await self._key(str(header.get("kid")))
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=["ES256"],
                audience=audience,
                issuer=self._issuer,
                leeway=5,
                options={"require": _REQUIRED},
            )
        except jwt.PyJWTError as error:
            raise VerificationFailed(type(error).__name__) from None
        if claims["product"] != PRODUCT or claims["client_id"] not in self._consumers:
            raise VerificationFailed("unknown_consumer")
        return claims

    async def _key(self, kid: str) -> jwt.PyJWK:
        async with self._lock:
            age = time.monotonic() - self._fetched
            # An unknown key id may be a new key, but must not let callers make us fetch all the time.
            if age > _KEYS_SECONDS or (kid not in self._keys and age > _KEYS_RETRY_SECONDS):
                try:
                    status, body = await _request(self._http, "GET", "/.well-known/jwks.json")
                    if status != 200:
                        raise PlatformUnavailable
                    self._keys = {key.key_id: key for key in jwt.PyJWKSet.from_dict(body).keys if key.key_id}
                except (PlatformUnavailable, jwt.PyJWTError):
                    raise VerificationUnavailable from None
                self._fetched = time.monotonic()
        if kid not in self._keys:
            raise VerificationFailed("unknown_key")
        return self._keys[kid]

    async def _still_active(self, token: str, claims: dict[str, Any]) -> None:
        try:
            status, body = await _request(
                self._http, "POST", "/oauth/introspect", data={"token": token, **self._credentials}
            )
        except PlatformUnavailable:
            raise VerificationUnavailable from None
        if status != 200 or not isinstance(body, dict):
            raise VerificationUnavailable
        if body.get("active") is not True or body.get("jti") != claims["jti"]:
            raise VerificationFailed("revoked")


class HttpCredits:
    def __init__(self, http: httpx.AsyncClient, api_key: str) -> None:
        self._http, self._headers = http, {"Authorization": f"Bearer {api_key}"}

    async def check(self, ticket: ChargeTicket) -> None:
        answer = await self._post(
            "/v1/entitlements/check", {"user_id": str(ticket.user_id), "feature": ticket.feature}
        )
        if answer.get("allowed") is not True:
            raise CreditRefused("not_entitled")

    async def consume(self, ticket: ChargeTicket) -> str:
        return self._transaction(
            await self._post(
                "/v1/credits/consume",
                {
                    "user_id": str(ticket.user_id),
                    "amount": ticket.amount,
                    "feature": ticket.feature,
                    "idempotency_key": ticket.consume_key,
                },
            )
        )

    async def refund(self, operation_id: uuid.UUID, transaction_id: str) -> str:
        body = {"transaction_id": transaction_id, "idempotency_key": refund_key(operation_id)}
        return self._transaction(await self._post("/v1/credits/refund", body))

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        status, answer = await _request(self._http, "POST", path, json=body, headers=self._headers)
        if status == 200 and isinstance(answer, dict):
            return answer
        # These four are decisions about this request. Everything else says nothing about the outcome.
        if status in {402, 404, 409, 422} or (
            status == 403 and self._code(answer) == "product_access_blocked"
        ):
            raise CreditRefused(self._code(answer))
        raise PlatformUnavailable

    @staticmethod
    def _code(answer: Any) -> str:
        error = answer.get("error") if isinstance(answer, dict) else None
        return str(error.get("code", "refused")) if isinstance(error, dict) else "refused"

    @staticmethod
    def _transaction(answer: dict[str, Any]) -> str:
        """The balance in the answer is dropped on purpose: Wanger AI keeps none."""
        try:
            return str(uuid.UUID(str(answer.get("transaction_id"))))
        except ValueError:
            raise PlatformUnavailable from None
