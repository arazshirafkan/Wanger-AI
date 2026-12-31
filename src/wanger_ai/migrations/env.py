from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, pool

from wanger_ai.core.db import Base
from wanger_ai.modules.inference import models as _inference
from wanger_ai.modules.platform import models as _platform
from wanger_ai.modules.usage import models as _usage

SCHEMAS = {m.SCHEMA for m in (_inference, _platform, _usage)}


def _ours(name: str | None, kind: str, _: object) -> bool:
    return kind != "schema" or name in SCHEMAS


engine = create_engine(context.config.attributes["url"], poolclass=pool.NullPool, hide_parameters=True)
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        include_schemas=True,
        include_name=_ours,
        version_table_schema="public",
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()
