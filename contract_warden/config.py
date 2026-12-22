import os
import re
import tomllib
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Self

from contract_warden.domain.errors import ConfigurationError

DEFAULT_S3_PREFIX = "contract_tests"

DEFAULT_EXCLUDE_PATTERNS = [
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

_STRING_SETTINGS = ["repository", "s3_bucket", "s3_prefix", "store"]


class StoreBackend(StrEnum):
    S3 = "s3"


@dataclass(frozen=True)
class Config:
    repository: str | None = None
    s3_bucket: str | None = None
    s3_prefix: str = DEFAULT_S3_PREFIX
    store: StoreBackend = StoreBackend.S3
    exclude: list[str] = field(default_factory=DEFAULT_EXCLUDE_PATTERNS.copy)
    # The directory scanned for @contract classes.
    root: Path = field(default_factory=Path.cwd)

    @classmethod
    def load(cls) -> Self:
        """Read the settings; only CLI commands call this, never code that runs on import."""
        table, root = _read_contract_warden_table()
        # Stripped so that "contracts/" and "contracts" are one prefix.
        s3_prefix = (_read_setting("s3_prefix", table) or "").strip("/")
        return cls(
            repository=_read_setting("repository", table),
            s3_bucket=_read_setting("s3_bucket", table),
            s3_prefix=s3_prefix or DEFAULT_S3_PREFIX,
            store=_parse_store(_read_setting("store", table) or StoreBackend.S3),
            exclude=[*DEFAULT_EXCLUDE_PATTERNS, *table.get("exclude", [])],
            root=root,
        )

    def require_repository(self) -> str:
        """Return the repository name; commands that scan local schemas need it."""
        if not self.repository:
            raise ConfigurationError(
                "set 'repository' in [tool.contract-warden] in pyproject.toml or via the"
                " CONTRACT_WARDEN_REPOSITORY env var"
            )
        # The repository is one segment of the store key.
        if "/" in self.repository:
            raise ConfigurationError(f"repository '{self.repository}' must not contain '/'")
        return self.repository


def _read_setting(name: str, table: dict[str, Any]) -> str | None:
    """A non-empty environment variable wins, so CI can override the committed settings."""
    return os.environ.get(f"CONTRACT_WARDEN_{name.upper()}") or table.get(name)


def _read_contract_warden_table() -> tuple[dict[str, Any], Path]:
    """Return the nearest ``[tool.contract-warden]`` table and the directory of its pyproject.toml.

    The search goes up from the current directory. Without a match: no settings and that directory.
    """
    current_directory = Path.cwd()
    for directory in [current_directory, *current_directory.parents]:
        pyproject = directory / "pyproject.toml"
        if not pyproject.is_file():
            continue
        try:
            document = tomllib.loads(pyproject.read_text("utf-8"))
        except tomllib.TOMLDecodeError as error:
            raise ConfigurationError(f"{pyproject} is not valid TOML: {error}.") from None
        table = document.get("tool", {}).get("contract-warden")
        if table is not None:
            _validate_contract_warden_table(table)
            return table, directory
    return {}, current_directory


def _validate_contract_warden_table(table: dict[str, Any]) -> None:
    valid_keys = sorted([*_STRING_SETTINGS, "exclude"])
    unknown_keys = sorted(set(table) - set(valid_keys))
    if unknown_keys:
        raise ConfigurationError(
            f"Unknown key(s) in [tool.contract-warden]: {', '.join(unknown_keys)}."
            f" Valid keys: {', '.join(valid_keys)}."
        )

    for name in _STRING_SETTINGS:
        value = table.get(name, "")
        if not isinstance(value, str):
            raise ConfigurationError(
                f"[tool.contract-warden] {name} must be a string, got {type(value).__name__}."
            )

    exclude = table.get("exclude", [])
    if not isinstance(exclude, list) or not all(isinstance(pattern, str) for pattern in exclude):
        raise ConfigurationError("[tool.contract-warden] exclude must be a list of strings.")
    for pattern in exclude:
        try:
            re.compile(pattern)
        except re.error as error:
            raise ConfigurationError(
                f"[tool.contract-warden] exclude pattern '{pattern}' is not a valid regex: {error}."
            ) from None


def _parse_store(name: str) -> StoreBackend:
    if name.lower() not in StoreBackend:
        options = ", ".join([f"'{backend}'" for backend in StoreBackend])
        raise ConfigurationError(f"Unrecognised store '{name}'. Valid options: {options}.")
    return StoreBackend(name.lower())
