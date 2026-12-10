"""Configuration loading.

Lookup order:
  1. xacml-validator.toml in the current working directory
  2. ~/.config/xacml-validator/config.toml
  3. Built-in defaults
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

_DEFAULT_SOURCE = "https://github.com/oasis-tcs/xacml-spec"
# The published specification draft this release is tested against: the tag CI pins, and the
# commit it resolved to when this release was made. Schemas are fetched by the commit, which
# cannot change; a tag can be re-pointed. A downloaded copy cached under the commit therefore
# cannot go stale. Naming the tag in configuration means the same commit. Any other reference
# (a branch such as main) is opt-in and draws a warning on every result.
PINNED_TAG = "v1.0-csd02"
PINNED_COMMIT = "4313f0fa80af8a0be3ba14b1f47491d51bfa5c03"
_DEFAULT_BRANCH = PINNED_TAG


def resolve_ref(ref: str) -> str:
    """The reference to fetch by: the pinned tag becomes its commit; anything else is as given."""
    return PINNED_COMMIT if ref == PINNED_TAG else ref


def is_pinned(ref: str) -> bool:
    return ref in (PINNED_TAG, PINNED_COMMIT)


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
        Path.cwd() / "xacml-validator.toml",
        Path.home() / ".config" / "xacml-validator" / "config.toml",
    ):
        if path.exists():
            with open(path, "rb") as f:
                return tomllib.load(f)
    return None
