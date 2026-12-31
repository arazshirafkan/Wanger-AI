from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence

from wanger_ai.core.errors import AppError
from wanger_ai.modules.access.domain import (
    AuthorizedCall,
    IdentityVerifier,
    VerificationFailed,
    VerificationUnavailable,
    seal,
)

log = logging.getLogger(__name__)
_MAX_TOKEN = 8_192


class RateLimiter:
    """Requests per minute, in this process only. It slows misuse; a stolen credential stays dangerous."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._window = -1
        self._counts: dict[str, int] = {}

    def hit(self, key: str, limit: int) -> None:
        window = int(self._clock() // 60)
        if window != self._window:
            self._window, self._counts = window, {}
        self._counts[key] = self._counts.get(key, 0) + 1
        if self._counts[key] > limit:
            raise AppError(429, "rate_limited", "Too many requests, try again in a minute")


class Access:
    def __init__(self, verifier: IdentityVerifier | None, service_limit: int, user_limit: int) -> None:
        self._verifier = verifier
        self._limits = service_limit, user_limit
        self._limiter = RateLimiter()

    async def authorize(self, authorization: Sequence[str], user_context: Sequence[str]) -> AuthorizedCall:
        """Every doubt ends in a refusal. A bad user context never turns into a call without a user."""
        if self._verifier is None or len(authorization) != 1 or len(user_context) > 1:
            raise self._refused("missing_or_repeated_credential")
        scheme, _, token = authorization[0].partition(" ")
        if scheme.lower() != "bearer" or not 0 < len(token) <= _MAX_TOKEN:
            raise self._refused("malformed_authorization")
        try:
            service = await self._verifier.verify_service(token)
            user = None
            if user_context:
                if not 0 < len(user_context[0]) <= _MAX_TOKEN:
                    raise VerificationFailed("malformed_user_context")
                user = await self._verifier.verify_user(user_context[0])
            call = seal(service, user)
        except VerificationFailed as error:
            raise self._refused(error.reason) from None
        except VerificationUnavailable:
            log.warning("identity could not be verified", extra={"reason": "verifier_unavailable"})
            raise AppError(503, "identity_unavailable", "Identity cannot be verified right now") from None
        self._limiter.hit(f"service:{service.client_id}", self._limits[0])
        if user is not None:
            self._limiter.hit(f"user:{user.user_id}", self._limits[1])
        return call

    @staticmethod
    def _refused(reason: str) -> AppError:
        log.warning("identity refused", extra={"reason": reason})
        return AppError(
            401, "unauthenticated", "A valid service identity, and user context if sent, is needed"
        )
