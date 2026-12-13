from __future__ import annotations

import dataclasses
import os
import tomllib
from pathlib import Path
from typing import TypedDict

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


class _SentinelTomlConfig(TypedDict, total=False):
    name: str
    s3_bucket: str
    s3_path: str
    exclude: list[str]


@dataclasses.dataclass(frozen=True)
class Config:
    """Application configuration.

    Built by :meth:`load` inside CLI command handlers only — never at import time, so importing
    any ``contract_sentinel`` module never reads the environment. Tests construct it directly.
    """

    name: str
    s3_bucket: str | None = None
    s3_path: str = "contract_tests"
    store: str = "s3"
    exclude: list[str] = dataclasses.field(default_factory=lambda: list(DEFAULT_EXCLUDE_PATTERNS))
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_default_region: str = "us-east-1"
    aws_endpoint_url: str | None = None

    @classmethod
    def load(cls) -> Config:
        """Read ``[tool.sentinel]`` in ``./pyproject.toml``, then environment variables.

        ``pyproject.toml`` wins over environment variables for ``name``, ``s3_bucket``,
        ``s3_path`` and ``exclude``. AWS credentials are env-var only: they must not appear in
        version-controlled files. Raises ``ValueError`` when ``name`` is absent from both.
        """
        toml = _read_sentinel_pyproject()
        name = toml.get("name") or os.environ.get("SENTINEL_NAME")
        if not name:
            raise ValueError(
                "set 'name' in [tool.sentinel] in pyproject.toml or via the SENTINEL_NAME env var"
            )
        return cls(
            name=name,
            s3_bucket=(
                toml.get("s3_bucket")
                or os.environ.get("SENTINEL_S3_BUCKET")
                or os.environ.get("S3_BUCKET")
            ),
            s3_path=toml.get("s3_path") or os.environ.get("SENTINEL_S3_PATH") or "contract_tests",
            store=os.environ.get("SENTINEL_STORE", "s3").lower(),
            # dict.fromkeys drops duplicates and keeps the defaults first.
            exclude=list(dict.fromkeys([*DEFAULT_EXCLUDE_PATTERNS, *toml.get("exclude", [])])),
            aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
            aws_default_region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
            aws_endpoint_url=os.environ.get("AWS_ENDPOINT_URL"),
        )


def _read_sentinel_pyproject() -> _SentinelTomlConfig:
    """Return the ``[tool.sentinel]`` table from pyproject.toml, or ``{}``."""
    pyproject = Path.cwd() / "pyproject.toml"
    if not pyproject.exists():
        return _SentinelTomlConfig()
    with pyproject.open("rb") as fh:
        data = tomllib.load(fh)
    return data.get("tool", {}).get("sentinel", {})
