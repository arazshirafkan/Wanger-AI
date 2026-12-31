"""What Wanger AI may ask of Wanger Platform about credits. Balances and the ledger stay there."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol, Self

from wanger_ai.modules.access.api import AuthorizedCall


class CreditRefused(Exception):
    """A definite no: nothing was charged."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class PlatformUnavailable(Exception):
    """No answer. For a consumption this means: it may or may not have happened."""


@dataclass(frozen=True, slots=True)
class ChargeTicket:
    """The right to charge one operation to one person. A bare user id is not enough to get one."""

    operation_id: uuid.UUID
    user_id: uuid.UUID
    feature: str
    amount: int

    @classmethod
    def issue(cls, call: AuthorizedCall, operation_id: uuid.UUID, feature: str, amount: int) -> Self:
        if not isinstance(call, AuthorizedCall) or call.user is None:
            raise TypeError("a charge needs an authorized call with a verified user")
        return cls(operation_id, call.user.user_id, feature, amount)

    @property
    def consume_key(self) -> str:
        return f"ai:{self.operation_id}:consume"


def refund_key(operation_id: uuid.UUID) -> str:
    return f"ai:{operation_id}:refund"


class Credits(Protocol):
    async def check(self, ticket: ChargeTicket) -> None:
        """Raises CreditRefused if the plan does not allow the feature."""

    async def consume(self, ticket: ChargeTicket) -> str:
        """Returns the transaction id. Repeating it with the same ticket charges once."""

    async def refund(self, operation_id: uuid.UUID, transaction_id: str) -> str:
        """Returns the whole amount. Repeating it refunds once."""
