from __future__ import annotations

import logging
from dataclasses import asdict, dataclass

from sqlalchemy.exc import SQLAlchemyError

from wanger_ai.core.db import Database
from wanger_ai.core.logging import correlation_id, request_id
from wanger_ai.modules.usage.models import GenerationRecord

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ModelCall:
    client_id: str
    provider: str
    model: str
    duration_ms: int
    prompt_id: str | None = None
    prompt_version: int | None = None
    error_category: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


class UsageRecorder:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def record(self, call: ModelCall) -> None:
        """A lost record is logged and does not spoil the answer. This must change before paid providers."""
        try:
            async with self._database.transaction() as session:
                session.add(
                    GenerationRecord(
                        request_id=request_id.get() or "none",
                        correlation_id=correlation_id.get() or "none",
                        status="failed" if call.error_category else "succeeded",
                        **asdict(call),
                    )
                )
        except (SQLAlchemyError, OSError):
            log.exception("usage was not recorded", extra={"provider": call.provider, "model": call.model})
