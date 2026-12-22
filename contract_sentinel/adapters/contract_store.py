from abc import ABC, abstractmethod
from collections.abc import Generator
from contextlib import contextmanager

from contract_sentinel.domain.errors import ContractStoreError


class ContractStore(ABC):
    """Reads and writes contract files. Keys are relative; the store adds its own prefix."""

    @abstractmethod
    def get_file(self, key: str) -> str | None:
        """Return the content stored at *key*, or None when there is none."""

    @abstractmethod
    def put_file(self, key: str, content: str) -> None:
        """Write *content* to *key*, overwriting what is there."""

    @abstractmethod
    def list_files(self) -> list[str]:
        """Return all keys, in any order."""

    @abstractmethod
    def delete_file(self, key: str) -> None:
        """Delete *key*. Does nothing when it does not exist."""


class S3ContractStore(ContractStore):
    """Credentials, region and endpoint come from boto3's standard chain."""

    def __init__(self, bucket: str, prefix: str) -> None:
        import boto3  # an optional extra

        self._bucket = bucket
        self._prefix = prefix
        self._client = boto3.client("s3")

    def get_file(self, key: str) -> str | None:
        with self._reporting_errors("read", key):
            try:
                response = self._client.get_object(Bucket=self._bucket, Key=self._full_key(key))
            except self._client.exceptions.NoSuchKey:
                return None
            return response["Body"].read().decode()

    def put_file(self, key: str, content: str) -> None:
        with self._reporting_errors("write", key):
            self._client.put_object(
                Bucket=self._bucket, Key=self._full_key(key), Body=content.encode()
            )

    def list_files(self) -> list[str]:
        paginator = self._client.get_paginator("list_objects_v2")
        pages = paginator.paginate(Bucket=self._bucket, Prefix=self._full_key(""))
        keys = []
        with self._reporting_errors("list", ""):
            for page in pages:
                for stored_object in page.get("Contents", []):
                    keys.append(stored_object["Key"].removeprefix(self._full_key("")))
        return keys

    def delete_file(self, key: str) -> None:
        with self._reporting_errors("delete", key):
            self._client.delete_object(Bucket=self._bucket, Key=self._full_key(key))

    def _full_key(self, key: str) -> str:
        return f"{self._prefix}/{key}"

    @contextmanager
    def _reporting_errors(self, operation: str, key: str) -> Generator[None]:
        """Turn missing credentials, an unknown bucket or a denied request into one line."""
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            yield
        except (BotoCoreError, ClientError) as error:
            raise ContractStoreError(
                f"S3 {operation} of s3://{self._bucket}/{self._full_key(key)} failed: {error}"
            ) from error
