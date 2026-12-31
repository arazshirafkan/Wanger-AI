"""MOCK Platform for development and tests. It proves our rules, not production security.

The names below are fixtures, deliberately unlike real tokens. No balance exists and no money moves.
"""

from __future__ import annotations

import uuid

from wanger_ai.modules.access.api import ServiceIdentity, UserContext, VerificationFailed
from wanger_ai.modules.platform.domain import ChargeTicket, CreditRefused, PlatformUnavailable, refund_key

_BAD = {"wrong-audience", "expired", "wrong-scope", "revoked"}
USER_1 = uuid.UUID("00000000-0000-4000-8000-000000000001")
USER_2 = uuid.UUID("00000000-0000-4000-8000-000000000002")


class MockIdentityVerifier:
    async def verify_service(self, token: str) -> ServiceIdentity:
        name = self._name(token, "mock-service-")
        if name not in {"a", "b"}:
            raise VerificationFailed("unknown_service")
        return ServiceIdentity(f"mock-client-{name}", f"mock-product-{name}", token)

    async def verify_user(self, token: str) -> UserContext:
        person, _, service = self._name(token, "mock-user-").partition("-of-")
        users = {"1": USER_1, "2": USER_2}
        if person not in users or service not in {"a", "b"}:
            raise VerificationFailed("unknown_user_context")
        return UserContext(users[person], f"mock-client-{service}", token)

    @staticmethod
    def _name(token: str, prefix: str) -> str:
        name = token.removeprefix(prefix)
        if name == token:
            raise VerificationFailed("wrong_kind")
        if name in _BAD:
            raise VerificationFailed(name)
        return name


class MockCredits:
    """Remembers transactions so that a repeat gives the same answer. `faults` makes the next calls fail."""

    def __init__(self) -> None:
        self.transactions: dict[str, tuple[object, str]] = {}
        self.refused: str | None = None
        self.faults: list[str] = []

    def _fault(self, step: str) -> None:
        if step in self.faults:
            self.faults.remove(step)
            raise PlatformUnavailable

    def _once(self, key: str, request: object) -> str:
        known = self.transactions.setdefault(key, (request, f"mock_{uuid.uuid4().hex}"))
        if known[0] != request:
            raise CreditRefused("idempotency_key_reused")
        return known[1]

    async def check(self, ticket: ChargeTicket) -> None:
        self._fault("check")
        if self.refused:
            raise CreditRefused(self.refused)

    async def consume(self, ticket: ChargeTicket) -> str:
        self._fault("consume")
        transaction = self._once(ticket.consume_key, ticket)
        self._fault("consume_answer")
        return transaction

    async def refund(self, operation_id: uuid.UUID, transaction_id: str) -> str:
        self._fault("refund")
        if transaction_id not in {found[1] for found in self.transactions.values()}:
            raise CreditRefused("not_found")
        return self._once(refund_key(operation_id), transaction_id)
