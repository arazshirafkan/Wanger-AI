from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from wanger_ai.core.db import Base

SCHEMA = "inference"
STATUSES = ("charging", "running", "succeeded", "failed", "rejected", "refund_pending", "refunded")


class Operation(Base):
    """One generation for one person: what is needed to trace and settle it. No text and no balance."""

    __tablename__ = "operations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    client_id: Mapped[str] = mapped_column(String(120))
    # Empty after the person deleted their Wanger account.
    user_id: Mapped[uuid.UUID | None]
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    request_id: Mapped[str] = mapped_column(String(64))
    feature: Mapped[str] = mapped_column(String(80))
    amount: Mapped[int]
    status: Mapped[str] = mapped_column(String(20))
    consume_transaction_id: Mapped[str | None] = mapped_column(String(64))
    refund_transaction_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("status IN ('" + "', '".join(STATUSES) + "')", name="status"),
        CheckConstraint("amount >= 0", name="amount"),
        Index(None, "user_id"),
        Index(None, "status", "updated_at"),
        {"schema": SCHEMA},
    )
