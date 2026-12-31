"""Storage of operations. Every change of state names the state it expects, so two workers cannot both win."""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from wanger_ai.core.db import Database
from wanger_ai.core.errors import AppError
from wanger_ai.core.logging import request_id
from wanger_ai.modules.access.api import UserContext
from wanger_ai.modules.inference.models import Operation

OPEN = ("charging", "running", "refund_pending")


class Operations:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def open(self, user: UserContext, key: str, body: bytes, feature: str, amount: int) -> Operation:
        """Raises 409 if this key was used before: a model call is never repeated by accident."""
        owner = f"{user.client_id}\n{user.user_id}\n{key}".encode()
        # Neither the key nor the text is stored. The text is hashed with the key, so it cannot be guessed.
        values = {
            "id": uuid.uuid4(),
            "client_id": user.client_id,
            "user_id": user.user_id,
            "key_hash": hashlib.sha256(owner).hexdigest(),
            "request_hash": hmac.new(key.encode(), body, hashlib.sha256).hexdigest(),
            "request_id": request_id.get() or "none",
            "feature": feature,
            "amount": amount,
            "status": "charging" if amount else "running",
        }
        async with self._database.transaction() as session:
            created: Operation | None = await session.scalar(
                insert(Operation).values(values).on_conflict_do_nothing().returning(Operation)
            )
            if created is not None:
                return created
            known = await session.scalar(select(Operation).where(Operation.key_hash == values["key_hash"]))
        if known is None or not hmac.compare_digest(known.request_hash, str(values["request_hash"])):
            raise AppError(409, "idempotency_key_reused", "This key belongs to a different request")
        raise AppError(
            409,
            "operation_exists",
            "This operation was already started; its text is not stored",
            operation_id=str(known.id),
            status=known.status,
        )

    async def move(self, operation_id: uuid.UUID, before: str, after: str, **values: Any) -> bool:
        async with self._database.transaction() as session:
            moved = await session.scalar(
                update(Operation)
                .where(Operation.id == operation_id, Operation.status == before)
                .values(status=after, **values)
                .returning(Operation.id)
            )
        return moved is not None

    async def touch(self, operation_id: uuid.UUID) -> None:
        async with self._database.transaction() as session:
            await session.execute(
                update(Operation)
                .where(Operation.id == operation_id, Operation.status.in_(OPEN))
                .values(updated_at=func.now())
            )

    async def find(self, user: UserContext, operation_id: uuid.UUID) -> Operation | None:
        async with self._database.transaction() as session:
            found: Operation | None = await session.scalar(
                select(Operation).where(
                    Operation.id == operation_id,
                    Operation.client_id == user.client_id,
                    Operation.user_id == user.user_id,
                )
            )
        return found

    async def stale(self, older_than: timedelta, limit: int) -> list[Operation]:
        async with self._database.transaction() as session:
            found = await session.scalars(
                select(Operation)
                .where(Operation.status.in_(OPEN), Operation.updated_at < func.now() - older_than)
                .order_by(Operation.updated_at)
                .limit(limit)
            )
            return list(found)


async def erase_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(update(Operation).where(Operation.user_id == user_id).values(user_id=None))
