"""Who is calling, and for whom. Two questions, two types that cannot stand in for each other."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Protocol


class VerificationFailed(Exception):
    """The credential is not acceptable. The reason is for our log, never for the caller."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class VerificationUnavailable(Exception):
    """The credential could not be checked. It is refused all the same."""


@dataclass(frozen=True, slots=True)
class ServiceIdentity:
    client_id: str
    product: str
    token_id: str


@dataclass(frozen=True, slots=True)
class UserContext:
    user_id: uuid.UUID
    client_id: str
    token_id: str


class IdentityVerifier(Protocol):
    async def verify_service(self, token: str) -> ServiceIdentity: ...

    async def verify_user(self, token: str) -> UserContext: ...


_SEAL = object()


@dataclass(frozen=True, slots=True)
class AuthorizedCall:
    """Proof that `authorize` ran. It guards against mistakes in our own code, not against hostile code."""

    service: ServiceIdentity
    user: UserContext | None
    seal: object = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.seal is not _SEAL:
            raise TypeError("only access.authorize creates an AuthorizedCall")


def seal(service: ServiceIdentity, user: UserContext | None) -> AuthorizedCall:
    if user is not None and user.client_id != service.client_id:
        raise VerificationFailed("user_context_of_another_service")
    return AuthorizedCall(service, user, _SEAL)
