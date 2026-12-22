import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import boto3
import pytest

from contract_warden.adapters.contract_store import S3ContractStore


@pytest.fixture(autouse=True)
def localstack() -> Iterator[None]:
    """Point every boto3 client at LocalStack with fake credentials, never at real AWS."""
    environment = {
        "AWS_ENDPOINT_URL": os.environ.get("AWS_ENDPOINT_URL", "http://localstack:4566"),
        "AWS_DEFAULT_REGION": "us-east-1",
        "AWS_ACCESS_KEY_ID": "test",
        "AWS_SECRET_ACCESS_KEY": "test",
    }
    with patch.dict(os.environ, environment):
        yield


@pytest.fixture()
def s3_bucket() -> str:
    bucket = f"test-contracts-{uuid.uuid4().hex}"
    boto3.client("s3").create_bucket(Bucket=bucket)
    return bucket


@pytest.fixture()
def s3_store(s3_bucket: str) -> S3ContractStore:
    return S3ContractStore(s3_bucket, "contract_tests")


@pytest.fixture()
def configured_project(project: Path, s3_bucket: str) -> Path:
    """A project named test-repo that uses the bucket of ``s3_store``."""
    (project / "pyproject.toml").write_text(
        f'[tool.contract-warden]\nrepository = "test-repo"\ns3_bucket = "{s3_bucket}"\n'
    )
    return project
