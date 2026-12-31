from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import DATABASE_URL
from wanger_ai import cli


@pytest.fixture(autouse=True)
def _environment(_schema: None, _no_network: None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("WAI_ENVIRONMENT", "test")
    monkeypatch.setenv("WAI_DATABASE_URL", DATABASE_URL)
    root = logging.getLogger()
    before = root.handlers[:], root.level
    yield
    root.handlers, root.level = before


def test_migrate_and_check() -> None:
    assert cli.main(["migrate"]) == 0
    assert cli.main(["check-migrations"]) == 0


def test_recover(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["recover"]) == 0
    assert json.loads(capsys.readouterr().out) == {"settled": 0}


def test_evaluate(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["evaluate", "summarize-basic"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert (report["pass_rate"], report["mock"], report["prompt"]["version"]) == (1.0, True, 2)
    assert cli.main(["evaluate", "summarize-basic", "--model", "mock/error"]) == 1
    assert "provider: unavailable" in capsys.readouterr().out


def test_openapi(tmp_path: Path) -> None:
    assert cli.main(["openapi", str(tmp_path / "x.json")]) == 0
    paths = json.loads((tmp_path / "x.json").read_text("utf-8"))["paths"]
    assert {p for p in paths if not p.startswith("/api/v1/")} == {"/health", "/ready"}


def test_serve_listens_on_this_machine_only(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr("uvicorn.run", lambda _, **options: seen.update(options))
    assert cli.main(["serve", "--port", "8123"]) == 0
    assert (seen["host"], seen["port"], seen["access_log"]) == ("127.0.0.1", 8123, False)
