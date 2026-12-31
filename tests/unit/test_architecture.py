"""Rules that import-linter does not express, and rules about the repository itself."""

from __future__ import annotations

import ast
import json
import re
import subprocess
from pathlib import Path

import pytest

from wanger_ai import cli

ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "src"
MODULES = "wanger_ai.modules."
FRAMEWORKS = {"fastapi", "starlette", "sqlalchemy", "httpx", "pydantic", "jwt"}


def violations(name: str, code: str) -> list[str]:
    """`name` is the dotted name of the file the code belongs to."""
    found = []
    own = name.removeprefix(MODULES).split(".")[0] if name.startswith(MODULES) else None
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.ImportFrom):
            targets = [node.module or ""]
        elif isinstance(node, ast.Import):
            targets = [alias.name for alias in node.names]
        else:
            continue
        for target in targets:
            if name.endswith(".domain") and target.split(".")[0] in FRAMEWORKS:
                found.append(f"{name} uses {target}")
            other = target.removeprefix(MODULES).split(".") if target.startswith(MODULES) else []
            if own and other and other[0] != own and other[1:] != ["api"]:
                found.append(f"{name} bypasses the api of {other[0]}")
    return found


def test_modules_use_each_other_only_through_api() -> None:
    files = {".".join(p.relative_to(SOURCE).with_suffix("").parts): p for p in SOURCE.rglob("*.py")}
    assert len(files) > 30
    assert [v for name, path in files.items() for v in violations(name, path.read_text("utf-8"))] == []


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("wanger_ai.modules.usage.service", "from wanger_ai.modules.gateway.service import ModelGateway"),
        ("wanger_ai.modules.usage.service", "import wanger_ai.modules.gateway.domain"),
        ("wanger_ai.modules.gateway.domain", "import sqlalchemy.orm"),
    ],
)
def test_the_check_finds_violations(name: str, code: str) -> None:
    assert violations(name, code)


def tracked() -> list[Path]:
    git = ["git", "ls-files", "--cached", "--others", "--exclude-standard"]
    names = subprocess.run(git, cwd=ROOT, check=True, capture_output=True, text=True).stdout  # noqa: S603
    return [ROOT / name for name in names.splitlines() if (ROOT / name).is_file()]


SECRETS = re.compile(
    r"wk_(live|test)_\w{8}|wcs_\w{16}|whs_\w{16}|sk-[\w-]{20}|gh[pousr]_\w{20}|github_pat_\w{10}|AKIA[0-9A-Z]{16}"
    r"|AIza[\w-]{30}|eyJ[\w-]{20}|BEGIN [A-Z ]*PRIVATE KEY-"
)


def test_no_secret_is_in_the_repository() -> None:
    files = tracked()
    assert len(files) > 50
    assert not [p.name for p in files if p.name.startswith(".env") and p.name != ".env.example"]
    assert [p.name for p in files if SECRETS.search(p.read_text("utf-8", errors="ignore"))] == []


def test_published_contract_matches_the_code() -> None:
    assert (ROOT / "contracts/openapi.json").read_text("utf-8") == cli.openapi()


def test_contract_has_no_way_to_name_a_person() -> None:
    contract = json.dumps(json.loads(cli.openapi())["components"]["schemas"]).lower()
    assert not re.search(r"user_id|telegram|balance", contract)


def test_no_module_for_excluded_features() -> None:
    folders = {p.name for p in (SOURCE / "wanger_ai/modules").iterdir() if p.is_dir()} - {"__pycache__"}
    assert folders == {"access", "evaluation", "gateway", "inference", "platform", "prompts", "usage"}
