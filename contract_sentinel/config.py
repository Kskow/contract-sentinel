from __future__ import annotations

import dataclasses
import os
import re
import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Any, TypedDict, cast

from contract_sentinel.domain.errors import ConfigurationError

DEFAULT_EXCLUDE_PATTERNS: list[str] = [
    r"(^|/)\.venv/",
    r"(^|/)venv/",
    r"(^|/)__pycache__/",
    r"(^|/)site-packages/",
    r"(^|/)node_modules/",
    r"(^|/)\.git/",
    r"(^|/)\.tox/",
    r"(^|/)\.nox/",
    r"(^|/)\.(mypy|pytest|ruff)_cache/",
    r"\.egg-info/",
    # Build output at the top level holds copies of the sources.
    r"^build/",
    r"^dist/",
]


class StoreBackend(StrEnum):
    """Where contracts are stored."""

    S3 = "s3"


class _SentinelTomlConfig(TypedDict, total=False):
    repository: str
    s3_bucket: str
    s3_prefix: str
    store: str
    exclude: list[str]


@dataclasses.dataclass(frozen=True)
class Config:
    """Application configuration.

    Built by :meth:`load` inside CLI command handlers only — never at import time, so importing
    any ``contract_sentinel`` module never reads the environment. Tests construct it directly.
    """

    repository: str | None = None
    s3_bucket: str | None = None
    s3_prefix: str = "contract_tests"
    store: StoreBackend = StoreBackend.S3
    exclude: list[str] = dataclasses.field(default_factory=lambda: list(DEFAULT_EXCLUDE_PATTERNS))
    # Scanned for @contract classes: where [tool.sentinel] is, else the current directory.
    root: Path = dataclasses.field(default_factory=Path.cwd)

    @classmethod
    def load(cls) -> Config:
        """Read ``SENTINEL_*`` environment variables, then ``[tool.sentinel]`` in pyproject.toml.

        A non-empty environment variable wins, so a CI job can override the committed
        settings (e.g. a staging bucket) without editing the file.
        """
        toml, root = _read_sentinel_pyproject()
        env = os.environ
        return cls(
            repository=env.get("SENTINEL_REPOSITORY") or toml.get("repository") or None,
            s3_bucket=env.get("SENTINEL_S3_BUCKET") or toml.get("s3_bucket") or None,
            # Stripped so "contracts/" and "contracts" share one prefix instead of splitting it.
            s3_prefix=(env.get("SENTINEL_S3_PREFIX") or toml.get("s3_prefix") or "").strip("/")
            or "contract_tests",
            store=_parse_store(env.get("SENTINEL_STORE") or toml.get("store") or "s3"),
            # dict.fromkeys drops duplicates and keeps the defaults first.
            exclude=list(dict.fromkeys([*DEFAULT_EXCLUDE_PATTERNS, *toml.get("exclude", [])])),
            root=root,
        )

    def require_repository(self) -> str:
        """Return the repository name; commands that scan local schemas need it."""
        if not self.repository:
            raise ConfigurationError(
                "set 'repository' in [tool.sentinel] in pyproject.toml or via the"
                " SENTINEL_REPOSITORY env var"
            )
        # The repository is one segment of the store key, <topic>/<role>/<repository>/<class>.
        if "/" in self.repository:
            raise ConfigurationError(f"repository '{self.repository}' must not contain '/'")
        return self.repository


def _read_sentinel_pyproject() -> tuple[_SentinelTomlConfig, Path]:
    """Return ``[tool.sentinel]`` from the nearest pyproject.toml that has one, and its directory;
    ``{}`` and cwd when none has one.

    The search starts at cwd and walks up, so a command run from a subdirectory still finds
    the project's settings.
    """
    cwd = Path.cwd()
    for directory in (cwd, *cwd.parents):
        pyproject = directory / "pyproject.toml"
        if not pyproject.is_file():
            continue
        try:
            with pyproject.open("rb") as fh:
                data = tomllib.load(fh)
        except tomllib.TOMLDecodeError as exc:
            raise ConfigurationError(f"{pyproject} is not valid TOML: {exc}.") from None
        if (table := data.get("tool", {}).get("sentinel")) is not None:
            _validate_sentinel_table(table)
            return cast("_SentinelTomlConfig", table), directory
    return _SentinelTomlConfig(), cwd


def _validate_sentinel_table(table: dict[str, Any]) -> None:
    """Reject what would otherwise be silently ignored or fail later with a traceback."""
    valid_keys = sorted(_SentinelTomlConfig.__optional_keys__)
    if unknown := sorted(set(table) - set(valid_keys)):
        raise ConfigurationError(
            f"Unknown key(s) in [tool.sentinel]: {', '.join(unknown)}."
            f" Valid keys: {', '.join(valid_keys)}."
        )
    for key, value in table.items():
        if key != "exclude" and not isinstance(value, str):
            raise ConfigurationError(
                f"[tool.sentinel] {key} must be a string, got {type(value).__name__}."
            )

    exclude = table.get("exclude", [])
    if not isinstance(exclude, list) or not all(isinstance(pattern, str) for pattern in exclude):
        raise ConfigurationError("[tool.sentinel] exclude must be a list of strings.")
    for pattern in exclude:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ConfigurationError(
                f"[tool.sentinel] exclude pattern '{pattern}' is not a valid regex: {exc}."
            ) from None


def _parse_store(value: str) -> StoreBackend:
    try:
        return StoreBackend(value.lower())
    except ValueError:
        options = ", ".join(f"'{backend}'" for backend in StoreBackend)
        raise ConfigurationError(
            f"Unrecognised store '{value}'. Valid options: {options}."
        ) from None
