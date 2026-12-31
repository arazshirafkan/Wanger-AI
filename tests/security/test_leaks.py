from __future__ import annotations

import logging as std
from collections.abc import Callable

import pytest

from tests.conftest import USER_1, A, World, settings
from wanger_ai.core import logging


async def test_text_and_credentials_stay_out_of_logs_database_and_errors(
    make: Callable[..., World], capsys: pytest.CaptureFixture[str]
) -> None:
    root = std.getLogger()
    before = root.handlers[:], root.level
    logging.configure("DEBUG")
    try:
        world = make(generation_credits=2, platform_webhook_secret="CANARY-webhook")
        text = "CANARY-prompt"
        good = {"messages": [{"role": "user", "content": text}]}
        assert (await world.http.post("/api/v1/generations", json=good, headers=USER_1)).status_code == 200
        bodies = [
            {**good, "model": f"mock/{text}"},
            {"messages": [{"role": text, "content": text}]},
            {"prompt": {"id": "answer", "variables": {text: 3}}},
            {"prompt": {"id": "answer", "variables": {text: text}}},
            {**good, text: 1},
        ]
        for body in bodies:
            refused = await world.http.post("/api/v1/generations", json=body, headers=A)
            assert refused.status_code >= 400
            assert "CANARY" not in refused.text
        await world.http.get("/api/v1/CANARY-path?q=CANARY-query", headers={"X-Correlation-ID": "CANARY id"})
        await world.http.get("/api/v1/models", headers={"Authorization": "Bearer CANARY-token"})
    finally:
        root.handlers, root.level = before
    written = capsys.readouterr().err
    assert '"event": "request"' in written
    for secret in ("CANARY", "mock-service-a", "mock-user-1", "key-00000001", "wanger_ai:wanger_ai"):
        assert secret not in written
    stored = "SELECT to_jsonb(t)::text AS row FROM {} t"
    for table in ("inference.operations", "usage.generation_records"):
        rows = await world.rows(stored.format(table))
        assert rows
        assert not any("CANARY" in row["row"] or "key-00000001" in row["row"] for row in rows)
    columns = "SELECT column_name AS c FROM information_schema.columns WHERE table_schema = 'usage'"
    assert "user_id" not in {row["c"] for row in await world.rows(columns)}


def test_settings_do_not_print_secrets() -> None:
    shown = repr(settings(platform_api_key="CANARY", anthropic_api_key="CANARY"))
    assert "CANARY" not in shown
    assert "wanger_ai:wanger_ai" not in shown
