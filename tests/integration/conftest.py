from __future__ import annotations

import os
import uuid
from typing import TYPE_CHECKING

import boto3
import pytest

from contract_sentinel.adapters.contract_store import S3ContractStore

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path

# Honour AWS_ENDPOINT_URL from the environment so the same tests work both
# inside Docker Compose (http://localstack:4566) and GitHub Actions (http://localhost:4566).
_ENDPOINT_URL = os.environ.get("AWS_ENDPOINT_URL", "http://localstack:4566")


@pytest.fixture(autouse=True)
def localstack_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point every boto3 client at LocalStack with fake credentials, never at real AWS."""
    monkeypatch.setenv("AWS_ENDPOINT_URL", _ENDPOINT_URL)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")


@pytest.fixture()
def s3_bucket() -> Generator[str, None, None]:
    """Create a uniquely-named S3 bucket and delete all objects inside after the test."""
    s3_client = boto3.client("s3")
    bucket_name = f"test-contracts-{uuid.uuid4().hex[:8]}"
    s3_client.create_bucket(Bucket=bucket_name)

    yield bucket_name

    # Delete all objects before removing the bucket (S3 requires an empty bucket).
    response = s3_client.list_objects_v2(Bucket=bucket_name)
    for obj in response.get("Contents", []):
        s3_client.delete_object(Bucket=bucket_name, Key=obj["Key"])
    s3_client.delete_bucket(Bucket=bucket_name)


@pytest.fixture()
def cli_env(s3_bucket: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Environment variable overrides for CLI integration tests.

    Wires the CliRunner invocation to the per-test LocalStack bucket so that
    Config.load() inside each command handler picks up the correct bucket name
    without touching the real environment. Commands run in *tmp_path*, the project they scan.
    """
    monkeypatch.chdir(tmp_path)
    return {
        "SENTINEL_REPOSITORY": "test-repo",
        "SENTINEL_S3_PREFIX": "contract_tests",
        "SENTINEL_S3_BUCKET": s3_bucket,
    }


@pytest.fixture()
def s3_store(s3_bucket: str) -> S3ContractStore:
    """S3ContractStore pointed at the test bucket on LocalStack."""
    return S3ContractStore(bucket=s3_bucket, prefix="contract_tests")
