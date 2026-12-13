from __future__ import annotations

import dataclasses
import os
import tomllib
from enum import StrEnum
from pathlib import Path
from typing import TypedDict

from contract_sentinel.domain.errors import ConfigurationError

DEFAULT_EXCLUDE_PATTERNS: list[str] = [
    r"(^|/)\.venv/",
    r"(^|/)venv/",
    r"(^|/)__pycache__/",
    r"(^|/)site-packages/",
    r"(^|/)node_modules/",
    r"(^|/)\.git/",
    r"(^|/)\.tox/",
    r"\.egg-info/",
]


class StoreBackend(StrEnum):
    """Where contracts are stored."""

    S3 = "s3"


class _SentinelTomlConfig(TypedDict, total=False):
    name: str
    s3_bucket: str
    s3_path: str
    store: str
    exclude: list[str]


@dataclasses.dataclass(frozen=True)
class Config:
    """Application configuration.

    Built by :meth:`load` inside CLI command handlers only — never at import time, so importing
    any ``contract_sentinel`` module never reads the environment. Tests construct it directly.
    """

    name: str | None = None
    s3_bucket: str | None = None
    s3_path: str = "contract_tests"
    store: StoreBackend = StoreBackend.S3
    exclude: list[str] = dataclasses.field(default_factory=lambda: list(DEFAULT_EXCLUDE_PATTERNS))

    @classmethod
    def load(cls) -> Config:
        """Read ``SENTINEL_*`` environment variables, then ``[tool.sentinel]`` in pyproject.toml.

        A non-empty environment variable wins, so a CI job can override the committed
        settings (e.g. a staging bucket) without editing the file.
        """
        toml = _read_sentinel_pyproject()
        env = os.environ
        return cls(
            name=env.get("SENTINEL_NAME") or toml.get("name") or None,
            s3_bucket=env.get("SENTINEL_S3_BUCKET") or toml.get("s3_bucket") or None,
            s3_path=env.get("SENTINEL_S3_PATH") or toml.get("s3_path") or "contract_tests",
            store=_parse_store(env.get("SENTINEL_STORE") or toml.get("store") or "s3"),
            # dict.fromkeys drops duplicates and keeps the defaults first.
            exclude=list(dict.fromkeys([*DEFAULT_EXCLUDE_PATTERNS, *toml.get("exclude", [])])),
        )

    def require_name(self) -> str:
        """Return the repository name; commands that scan local schemas need it."""
        if not self.name:
            raise ConfigurationError(
                "set 'name' in [tool.sentinel] in pyproject.toml or via the SENTINEL_NAME env var"
            )
        return self.name


def _read_sentinel_pyproject() -> _SentinelTomlConfig:
    """Return the ``[tool.sentinel]`` table from pyproject.toml, or ``{}``."""
    pyproject = Path.cwd() / "pyproject.toml"
    if not pyproject.exists():
        return _SentinelTomlConfig()
    with pyproject.open("rb") as fh:
        data = tomllib.load(fh)
    return data.get("tool", {}).get("sentinel", {})


def _parse_store(value: str) -> StoreBackend:
    try:
        return StoreBackend(value.lower())
    except ValueError:
        options = ", ".join(f"'{backend}'" for backend in StoreBackend)
        raise ConfigurationError(
            f"Unrecognised store '{value}'. Valid options: {options}."
        ) from None
