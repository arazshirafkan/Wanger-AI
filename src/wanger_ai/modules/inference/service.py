"""Runs one generation: record, charge, call the model, settle. ADR-0005 explains the order."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import timedelta

from wanger_ai.core.errors import AppError
from wanger_ai.modules.access.api import AuthorizedCall
from wanger_ai.modules.gateway.api import (
    GenerationRequest,
    GenerationResult,
    ModelGateway,
    ProviderError,
    UnknownModel,
)
from wanger_ai.modules.inference.models import Operation
from wanger_ai.modules.inference.operations import Operations
from wanger_ai.modules.platform.api import ChargeTicket, CreditRefused, Credits, PlatformUnavailable
from wanger_ai.modules.usage.api import ModelCall, UsageRecorder

log = logging.getLogger(__name__)

_STATUS = {
    "timeout": 504,
    "rate_limited": 503,
    "unavailable": 503,
    "rejected": 422,
    "refused": 422,
    "invalid_response": 502,
    "internal": 502,
}


@dataclass(frozen=True, slots=True)
class Command:
    request: GenerationRequest
    prompt: tuple[str, int] | None
    body: bytes


@dataclass(frozen=True, slots=True)
class Outcome:
    id: uuid.UUID
    result: GenerationResult
    credits_charged: int


class GenerationService:
    def __init__(
        self,
        gateway: ModelGateway,
        usage: UsageRecorder,
        operations: Operations,
        credits: Credits | None,
        *,
        feature: str,
        price: int,
    ) -> None:
        self._gateway, self._usage, self.operations, self._credits = gateway, usage, operations, credits
        self._feature, self._price = feature, price

    async def generate(self, call: AuthorizedCall, command: Command, key: str | None) -> Outcome:
        try:
            self._gateway.describe(command.request.model)
        except UnknownModel:
            raise AppError(404, "unknown_model", "This model is not available") from None
        if call.user is None:
            if self._price:
                raise AppError(403, "user_context_required", "This operation needs a verified user")
            return Outcome(uuid.uuid4(), await self._call_model(call, command), 0)
        if key is None:
            raise AppError(400, "idempotency_key_required", "Send an Idempotency-Key for a user's operation")
        operation = await self.operations.open(call.user, key, command.body, self._feature, self._price)
        transaction = await self._charge(call, operation) if self._price else None
        try:
            result = await self._call_model(call, command)
        except AppError:
            await self._give_back(operation, transaction)
            raise
        if not await self.operations.move(operation.id, "running", "succeeded"):
            raise self._expired()
        return Outcome(operation.id, result, self._price)

    async def _charge(self, call: AuthorizedCall, operation: Operation) -> str:
        if self._credits is None:
            await self.operations.move(operation.id, "charging", "rejected")
            raise AppError(503, "billing_unavailable", "Credits cannot be checked right now")
        ticket = ChargeTicket.issue(call, operation.id, operation.feature, operation.amount)
        try:
            await self._credits.check(ticket)
        except PlatformUnavailable:  # nothing was charged yet, so the operation can end here
            await self.operations.move(operation.id, "charging", "rejected")
            raise AppError(503, "billing_unavailable", "Credits cannot be checked right now") from None
        except CreditRefused as refusal:
            raise await self._not_allowed(operation, refusal) from None
        try:
            transaction = await self._credits.consume(ticket)
        except PlatformUnavailable:  # unknown outcome: recovery settles it
            log.error("consumption without an answer", extra={"operation_id": str(operation.id)})
            raise AppError(503, "billing_unavailable", "Credits cannot be checked right now") from None
        except CreditRefused as refusal:
            raise await self._not_allowed(operation, refusal) from None
        if not await self.operations.move(
            operation.id, "charging", "running", consume_transaction_id=transaction
        ):
            raise self._expired()
        return transaction

    async def _not_allowed(self, operation: Operation, refusal: CreditRefused) -> AppError:
        await self.operations.move(operation.id, "charging", "rejected")
        log.info("credits refused", extra={"operation_id": str(operation.id), "reason": refusal.code})
        if refusal.code == "insufficient_credits":
            return AppError(402, "insufficient_credits", "There are not enough credits")
        return AppError(403, "not_entitled", "This person may not use this feature")

    async def _call_model(self, call: AuthorizedCall, command: Command) -> GenerationResult:
        model = self._gateway.describe(command.request.model)
        prompt_id, prompt_version = command.prompt or (None, None)
        started = time.perf_counter()

        def facts(**more: object) -> ModelCall:
            return ModelCall(
                client_id=call.service.client_id,
                provider=model.provider,
                model=model.id,
                duration_ms=round((time.perf_counter() - started) * 1000),
                prompt_id=prompt_id,
                prompt_version=prompt_version,
                **more,  # type: ignore[arg-type]
            )

        try:
            result = await self._gateway.generate(command.request)
        except ProviderError as error:
            await self._usage.record(facts(error_category=error.category))
            raise AppError(
                _STATUS[error.category],
                f"provider_{error.category}",
                "The model gave no usable answer",
                retryable=error.retryable,
            ) from None
        usage = result.answer.usage
        await self._usage.record(
            facts(
                input_tokens=usage.input_tokens if usage else None,
                output_tokens=usage.output_tokens if usage else None,
            )
        )
        return result

    async def _give_back(self, operation: Operation, transaction: str | None) -> None:
        if transaction is None:
            await self.operations.move(operation.id, "running", "failed")
        elif await self.operations.move(operation.id, "running", "refund_pending"):
            await self._refund(operation.id, transaction)

    async def _refund(self, operation_id: uuid.UUID, transaction: str) -> bool:
        assert self._credits is not None  # noqa: S101 - a transaction exists only if credits do
        try:
            refund = await self._credits.refund(operation_id, transaction)
        except (PlatformUnavailable, CreditRefused) as error:
            log.error(
                "refund still open",
                extra={"operation_id": str(operation_id), "reason": getattr(error, "code", "unavailable")},
            )
            return False
        return await self.operations.move(
            operation_id, "refund_pending", "refunded", refund_transaction_id=refund
        )

    @staticmethod
    def _expired() -> AppError:
        return AppError(409, "operation_expired", "This operation took too long and was settled")

    async def recover(self, older_than: timedelta, limit: int = 100) -> int:
        """Settles operations that a crash or an outage left open. It never calls a model."""
        settled = 0
        for operation in await self.operations.stale(older_than, limit):
            if await self._settle(operation):
                settled += 1
            else:  # to the back of the queue, so that it cannot keep others from being settled
                await self.operations.touch(operation.id)
        return settled

    async def _settle(self, operation: Operation) -> bool:
        status, transaction = operation.status, operation.consume_transaction_id
        if status == "running" and transaction is None:
            return await self.operations.move(operation.id, "running", "failed")
        if self._credits is None:
            return False
        if status == "charging":
            if operation.user_id is None:  # the account, and its credits, no longer exist
                return await self.operations.move(operation.id, "charging", "failed")
            # The same key again tells us whether it was charged, without charging twice.
            ticket = ChargeTicket(operation.id, operation.user_id, operation.feature, operation.amount)
            try:
                transaction = await self._credits.consume(ticket)
            except PlatformUnavailable:
                return False
            except CreditRefused as refusal:
                if refusal.code == "insufficient_credits":  # a charge that happened would have been repeated
                    return await self.operations.move(operation.id, "charging", "rejected")
                # Membership is checked before the key: a blocked person may have been charged. Keep it open.
                log.error(
                    "consumption cannot be settled",
                    extra={"operation_id": str(operation.id), "reason": refusal.code},
                )
                return False
        if status != "refund_pending" and not await self.operations.move(
            operation.id, status, "refund_pending", consume_transaction_id=transaction
        ):
            return False
        return transaction is not None and await self._refund(operation.id, transaction)
