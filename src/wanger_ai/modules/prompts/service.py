"""Versioned prompts from files. A published version never changes: the index holds its checksum."""

from __future__ import annotations

import hashlib
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

_PLACEHOLDER = re.compile(r"\{\{([a-z][a-z0-9_]*)\}\}")


class PromptCatalogError(Exception):
    """The files are wrong. The application must not start."""


class UnknownPrompt(Exception):
    pass


class WrongVariables(Exception):
    pass


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Index(_Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,63}$")
    description: str = Field(min_length=1)
    current: int = Field(ge=1)
    checksums: dict[int, str]


class _Version(_Strict):
    version: int = Field(ge=1)
    variables: tuple[str, ...]
    system: str = Field(min_length=1)
    user: str = Field(min_length=1)


@dataclass(frozen=True, slots=True)
class RenderedPrompt:
    id: str
    version: int
    system: str
    user: str


class PromptCatalog:
    def __init__(self, folder: Path) -> None:
        self._current: dict[str, int] = {}
        self._versions: dict[tuple[str, int], _Version] = {}
        for index in sorted(folder.glob("*/index.toml")):
            self._load(index)

    def _load(self, path: Path) -> None:
        try:
            index = _Index.model_validate(tomllib.loads(path.read_text("utf-8")))
            files = {file.stem for file in path.parent.glob("*.toml")} - {"index"}
            if index.id != path.parent.name or files != {str(number) for number in index.checksums}:
                raise ValueError("the index does not match the files")
            for number, checksum in index.checksums.items():
                raw = (path.parent / f"{number}.toml").read_bytes()
                if hashlib.sha256(raw).hexdigest() != checksum:
                    raise ValueError(f"version {number} was changed; add a new version instead")
                version = _Version.model_validate(tomllib.loads(raw.decode("utf-8")))
                used = set(_PLACEHOLDER.findall(version.system + version.user))
                if version.version != number or used != set(version.variables):
                    raise ValueError(f"version {number} has a wrong number or wrong variables")
                self._versions[index.id, number] = version
            if (index.id, index.current) not in self._versions:
                raise ValueError("the current version does not exist")
        except (ValueError, ValidationError, OSError) as error:
            raise PromptCatalogError(f"prompt {path.parent.name}: {error}") from error
        self._current[index.id] = index.current

    def render(self, prompt_id: str, version: int | None, variables: Mapping[str, str]) -> RenderedPrompt:
        number = self._current.get(prompt_id) if version is None else version
        found = self._versions.get((prompt_id, number)) if number is not None else None
        if found is None or number is None:
            raise UnknownPrompt
        if set(variables) != set(found.variables):
            raise WrongVariables

        def fill(template: str) -> str:  # one pass: a value that looks like a placeholder stays text
            return _PLACEHOLDER.sub(lambda match: variables[match[1]], template)

        return RenderedPrompt(prompt_id, number, fill(found.system), fill(found.user))
