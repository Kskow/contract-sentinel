from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


class ContractStore(ABC):
    """Abstract store for reading and writing contract documents.

    All keys are relative — implementations are responsible for any path prefixing.
    """

    @abstractmethod
    def get_file(self, key: str) -> str | None:
        """Return the string content stored at *key*, or None when nothing is stored there."""
        ...

    @abstractmethod
    def put_file(self, key: str, content: str) -> None:
        """Write *content* (UTF-8 string) to *key*, overwriting any existing value."""
        ...

    @abstractmethod
    def list_files(self, prefix: str) -> list[str]:
        """Return all keys that start with *prefix*, in no particular order."""
        ...

    @abstractmethod
    def delete_file(self, key: str) -> None:
        """Permanently remove the object at *key*.  No-op if the key does not exist."""
        ...


class S3ContractStore(ContractStore):
    """ContractStore implementation backed by AWS S3.

    boto3 is imported lazily inside ``__init__`` so this module loads safely
    without the s3 extra installed. All keys exposed to callers are relative —
    the ``path`` prefix is prepended internally for every S3 operation.

    Credentials, region and endpoint come from boto3's standard chain (environment
    variables such as ``AWS_ENDPOINT_URL``, shared config/profiles, SSO, or an IAM role).
    """

    def __init__(self, bucket: str, path: str) -> None:
        import boto3

        self._bucket = bucket
        self._path = path
        self._client: S3Client = boto3.client("s3")

    def get_file(self, key: str) -> str | None:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=self._full_key(key))
        except self._client.exceptions.NoSuchKey:
            return None
        return response["Body"].read().decode("utf-8")

    def put_file(self, key: str, content: str) -> None:
        self._client.put_object(
            Bucket=self._bucket,
            Key=self._full_key(key),
            Body=content.encode("utf-8"),
        )

    def list_files(self, prefix: str) -> list[str]:
        paginator = self._client.get_paginator("list_objects_v2")
        # Strip the path prefix so callers always receive relative keys.
        strip_len = len(self._path) + 1  # +1 for the "/" separator
        return [
            obj["Key"][strip_len:]
            for page in paginator.paginate(Bucket=self._bucket, Prefix=self._full_key(prefix))
            for obj in page.get("Contents", [])
        ]

    def delete_file(self, key: str) -> None:
        self._client.delete_object(Bucket=self._bucket, Key=self._full_key(key))

    def _full_key(self, key: str) -> str:
        return f"{self._path}/{key}"
