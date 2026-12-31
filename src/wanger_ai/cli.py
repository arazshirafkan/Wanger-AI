from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import uvicorn
from pydantic import ValidationError

from wanger_ai.core import logging, migrate
from wanger_ai.core.config import Settings
from wanger_ai.main import CATALOG, build, create_app
from wanger_ai.modules.evaluation import api as evaluation


async def _evaluate(settings: Settings, name: str, model: str, version: int | None) -> dict[str, object]:
    services = build(settings)
    try:
        dataset = evaluation.load(CATALOG / "evaluations" / f"{name}.toml")
        return await evaluation.evaluate(dataset, model, version, services.prompts, services.gateway)
    finally:
        await services.close()


async def _recover(settings: Settings) -> int:
    services = build(settings)
    try:
        return await services.generation.recover(services.recovery_age)
    finally:
        await services.close()


def openapi() -> str:
    """The public contract. It needs no database and contains no setting of this machine."""
    settings = Settings.model_validate(
        {
            "environment": "test",
            "database_url": "postgresql://unused/unused",
            "platform_webhook_secret": "unused",
        }
    )
    return (
        json.dumps(create_app(build(settings)).openapi(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wanger-ai")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="run the API on this machine")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("migrate", help="bring the database to the newest migration")
    commands.add_parser("check-migrations", help="fail if models and migrations disagree")
    commands.add_parser("recover", help="settle operations that a crash left open; run it every few minutes")
    export = commands.add_parser("openapi", help="write the public contract")
    export.add_argument("path", type=Path)
    test = commands.add_parser("evaluate", help="run a regression dataset against a model")
    test.add_argument("dataset", choices=sorted(p.stem for p in (CATALOG / "evaluations").glob("*.toml")))
    test.add_argument("--model")
    test.add_argument("--prompt-version", type=int)
    test.add_argument("--min-pass-rate", type=float, default=1.0)
    return parser


def main(arguments: list[str] | None = None) -> int:
    options = _parser().parse_args(arguments)
    if options.command == "openapi":
        options.path.write_text(openapi(), "utf-8")
        return 0
    try:
        settings = Settings()  # values come from the environment
    except ValidationError as error:
        for problem in error.errors(include_input=False, include_url=False, include_context=False):
            name = "_".join(str(part) for part in problem["loc"][:1]).upper()
            print(f"configuration: {'WAI_' + name + ': ' if name else ''}{problem['msg']}", file=sys.stderr)
        return 2
    logging.configure(settings.log_level)
    url = settings.database_url.get_secret_value()
    match options.command:
        case "serve":
            app = create_app(build(settings))
            uvicorn.run(app, host="127.0.0.1", port=options.port, log_config=None, access_log=False)
        case "migrate":
            migrate.upgrade(url)
        case "check-migrations":
            migrate.check(url)
        case "recover":
            print(json.dumps({"settled": asyncio.run(_recover(settings))}))
        case "evaluate":
            model = options.model or settings.default_model
            report = asyncio.run(_evaluate(settings, options.dataset, model, options.prompt_version))
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if float(str(report["pass_rate"])) >= options.min_pass_rate else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
