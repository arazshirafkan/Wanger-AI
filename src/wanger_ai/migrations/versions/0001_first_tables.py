"""first tables

Revision ID: 0001
Revises:
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


SCHEMAS = ("inference", "platform", "usage")


def upgrade() -> None:
    for schema in SCHEMAS:
        op.execute(f"CREATE SCHEMA {schema}")
    op.create_table(
        "operations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.String(length=120), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("feature", sa.String(length=80), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("consume_transaction_id", sa.String(length=64), nullable=True),
        sa.Column("refund_transaction_id", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('charging', 'running', 'succeeded', 'failed', "
            "'rejected', 'refund_pending', 'refunded')",
            name=op.f("ck_operations_status"),
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_operations_amount")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_operations")),
        sa.UniqueConstraint("key_hash", name=op.f("uq_operations_key_hash")),
        schema="inference",
    )
    op.create_index(
        op.f("ix_operations_status_updated_at"),
        "operations",
        ["status", "updated_at"],
        unique=False,
        schema="inference",
    )
    op.create_index(
        op.f("ix_operations_user_id"), "operations", ["user_id"], unique=False, schema="inference"
    )
    op.create_table(
        "received_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(length=80), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_received_events")),
        schema="platform",
    )
    op.create_table(
        "generation_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("correlation_id", sa.String(length=64), nullable=False),
        sa.Column("client_id", sa.String(length=120), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("prompt_id", sa.String(length=64), nullable=True),
        sa.Column("prompt_version", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error_category", sa.String(length=40), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_generation_records")),
        schema="usage",
    )
    op.create_index(
        op.f("ix_generation_records_created_at"),
        "generation_records",
        ["created_at"],
        unique=False,
        schema="usage",
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_generation_records_created_at"), table_name="generation_records", schema="usage")
    op.drop_table("generation_records", schema="usage")
    op.drop_table("received_events", schema="platform")
    op.drop_index(op.f("ix_operations_user_id"), table_name="operations", schema="inference")
    op.drop_index(op.f("ix_operations_status_updated_at"), table_name="operations", schema="inference")
    op.drop_table("operations", schema="inference")
    for schema in SCHEMAS:
        op.execute(f"DROP SCHEMA {schema}")
