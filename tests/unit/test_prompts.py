from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from wanger_ai.main import CATALOG
from wanger_ai.modules.prompts.api import PromptCatalog, PromptCatalogError, UnknownPrompt, WrongVariables

GOOD = 'version = 1\nvariables = ["a", "b"]\nsystem = "S {{a}}"\nuser = "U {{b}}"\n'


def write(folder: Path, version: str = GOOD, index: str = "", checksum: str | None = None) -> Path:
    home = folder / "demo"
    home.mkdir()
    (home / "1.toml").write_text(version, "utf-8")
    checksum = checksum or hashlib.sha256(version.encode()).hexdigest()
    default = f'id = "demo"\ndescription = "d"\ncurrent = 1\n[checksums]\n1 = "{checksum}"\n'
    (home / "index.toml").write_text(index or default, "utf-8")
    return folder


def test_versions_of_the_real_catalog() -> None:
    catalog = PromptCatalog(CATALOG / "prompts")
    old = catalog.render("summarize", 1, {"text": "T"})
    current = catalog.render("summarize", None, {"text": "T", "sentences": "2"})
    assert (old.version, old.user, current.version) == (1, "T", 2)
    assert "at most 2 sentences" in current.system
    for name, version in (("none", None), ("summarize", 9)):
        with pytest.raises(UnknownPrompt):
            catalog.render(name, version, {})


def test_values_are_never_a_template(tmp_path: Path) -> None:
    rendered = PromptCatalog(write(tmp_path)).render("demo", None, {"a": "{{b}}", "b": r"\1 {{a}}"})
    assert (rendered.system, rendered.user) == ("S {{b}}", r"U \1 {{a}}")


@pytest.mark.parametrize("variables", [{}, {"a": "1"}, {"a": "1", "b": "2", "c": "3"}])
def test_missing_or_unknown_variables(tmp_path: Path, variables: dict[str, str]) -> None:
    with pytest.raises(WrongVariables):
        PromptCatalog(write(tmp_path)).render("demo", 1, variables)


@pytest.mark.parametrize(
    "broken",
    [
        {"checksum": "0" * 64},
        {"version": GOOD.replace("version = 1", "version = 2")},
        {"version": GOOD.replace('"b"]', '"b", "c"]')},
        {"version": GOOD.replace("{{b}}", "{{x}}")},
        {"version": GOOD + "extra = 1\n"},
        {"version": "not toml"},
        {"index": 'id = "demo"\n'},
        {"index": 'id = "demo"\ndescription = "d"\ncurrent = 1\n[checksums]\n'},
        {"index": 'id = "other"\ndescription = "d"\ncurrent = 1\n[checksums]\n1 = "x"\n'},
    ],
)
def test_a_wrong_catalog_stops_the_start(tmp_path: Path, broken: dict[str, str]) -> None:
    with pytest.raises(PromptCatalogError):
        PromptCatalog(write(tmp_path, **broken))


def test_current_must_exist(tmp_path: Path) -> None:
    checksum = hashlib.sha256(GOOD.encode()).hexdigest()
    index = f'id = "demo"\ndescription = "d"\ncurrent = 2\n[checksums]\n1 = "{checksum}"\n'
    with pytest.raises(PromptCatalogError, match="current"):
        PromptCatalog(write(tmp_path, index=index))
