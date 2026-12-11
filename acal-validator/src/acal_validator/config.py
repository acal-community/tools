"""Configuration for acal-validate: one file for every validator it runs.

The validators' own files (yacal-validator.toml and the like) are not read by acal-validate.

Lookup order:
  1. acal-validator.toml in the current working directory
  2. ~/.config/acal-validator/config.toml
  3. Built-in defaults
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

_DEFAULT_SOURCE = "https://github.com/oasis-tcs/xacml-spec"
# The published release every validator is tested against. Each validator fetches it by the
# commit the tag pointed to, and warns on any other reference.
_DEFAULT_BRANCH = "v1.0-csd02"


@dataclass
class SchemasConfig:
    source: str = _DEFAULT_SOURCE
    branch: str = _DEFAULT_BRANCH


@dataclass
class Config:
    schemas: SchemasConfig = field(default_factory=SchemasConfig)


def load() -> Config:
    cfg = Config()
    data = _read_toml()
    if data and "schemas" in data:
        s = data["schemas"]
        cfg.schemas.source = s.get("source", _DEFAULT_SOURCE)
        cfg.schemas.branch = s.get("branch", _DEFAULT_BRANCH)
    return cfg


def _read_toml() -> dict | None:
    for path in (
        Path.cwd() / "acal-validator.toml",
        Path.home() / ".config" / "acal-validator" / "config.toml",
    ):
        if path.exists():
            with open(path, "rb") as f:
                return tomllib.load(f)
    return None
