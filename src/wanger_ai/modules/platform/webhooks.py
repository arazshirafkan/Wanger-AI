"""Signed events from the Platform. Only `user.deleted` has an effect."""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from wanger_ai.core.db import Database
from wanger_ai.core.errors import AppError
from wanger_ai.modules.platform.client import PRODUCT
from wanger_ai.modules.platform.models import ReceivedEvent

log = logging.getLogger(__name__)
Eraser = Callable[[AsyncSession, uuid.UUID], Awaitable[None]]
_SIGNATURE = re.compile(r"t=(\d{1,12}),v1=([0-9a-f]{64})")
_TOLERANCE_SECONDS = 300


class _Event(BaseModel):
    id: uuid.UUID
    type: str
    product: str


class _UserDeleted(BaseModel):
    user_id: uuid.UUID


class _DeletionEvent(_Event):
    data: _UserDeleted


def signature_valid(secret: str, header: str, body: bytes, now: float) -> bool:
    match = _SIGNATURE.fullmatch(header)
    if match is None or abs(now - int(match[1])) > _TOLERANCE_SECONDS:
        return False
    expected = hmac.new(secret.encode(), match[1].encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, match[2])


def router(database: Database, secret: str, erasers: Sequence[Eraser]) -> APIRouter:
    routes = APIRouter(prefix="/api/v1/platform", tags=["Platform"])

    @routes.post("/events", status_code=204)
    async def receive(request: Request) -> Response:
        body = await request.body()
        if not signature_valid(secret, request.headers.get("wanger-signature", ""), body, time.time()):
            raise AppError(401, "invalid_signature", "The signature is not valid")
        try:
            event = _Event.model_validate_json(body)
            if event.product != PRODUCT or event.type != "user.deleted":
                return Response(status_code=204)
            user_id = _DeletionEvent.model_validate_json(body).data.user_id
        except ValidationError:
            raise AppError(422, "validation_failed", "The event is not valid") from None
        async with database.transaction() as session:
            fresh = await session.scalar(
                insert(ReceivedEvent)
                .values(id=event.id, type=event.type)
                .on_conflict_do_nothing()
                .returning(ReceivedEvent.id)
            )
            if fresh is not None:
                for erase in erasers:
                    await erase(session, user_id)
                log.info("user erased", extra={"event_type": event.type})
        return Response(status_code=204)

    return routes
