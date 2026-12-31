from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory


def config(url: str) -> Config:
    result = Config()
    result.set_main_option("script_location", str(Path(__file__).parents[1] / "migrations"))
    result.attributes["url"] = url  # not a main option: those are interpolated and printed
    return result


def head() -> str | None:
    return ScriptDirectory.from_config(config("")).get_current_head()


def upgrade(url: str, revision: str = "head") -> None:
    command.upgrade(config(url), revision)


def downgrade(url: str, revision: str) -> None:
    command.downgrade(config(url), revision)


def check(url: str) -> None:
    """Raises if the models and the migrations disagree."""
    command.check(config(url))
