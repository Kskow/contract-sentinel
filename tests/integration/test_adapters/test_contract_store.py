from __future__ import annotations

import pytest

from contract_sentinel.adapters.contract_store import S3ContractStore
from contract_sentinel.domain.errors import ContractStoreError


class TestS3ContractStore:
    def test_put_get_roundtrip(self, s3_store: S3ContractStore) -> None:
        content = '{"topic": "orders", "role": "producer"}'

        s3_store.put_file("orders/producer.json", content)

        assert s3_store.get_file("orders/producer.json") == content

    def test_get_file_returns_none_for_missing_key(self, s3_store: S3ContractStore) -> None:
        assert s3_store.get_file("orders/nonexistent.json") is None

    def test_list_files_returns_all_keys_under_prefix(self, s3_store: S3ContractStore) -> None:
        s3_store.put_file("orders/v1.json", '{"version": "1"}')
        s3_store.put_file("orders/v2.json", '{"version": "2"}')

        keys = s3_store.list_files("orders/")

        assert set(keys) == {"orders/v1.json", "orders/v2.json"}

    def test_list_files_returns_empty_for_unknown_prefix(self, s3_store: S3ContractStore) -> None:
        assert s3_store.list_files("nonexistent/") == []

    def test_list_files_does_not_include_keys_outside_prefix(
        self, s3_store: S3ContractStore
    ) -> None:
        s3_store.put_file("orders/producer.json", "{}")
        s3_store.put_file("payments/producer.json", "{}")

        keys = s3_store.list_files("orders/")

        assert keys == ["orders/producer.json"]

    def test_put_is_idempotent(self, s3_store: S3ContractStore) -> None:
        s3_store.put_file("orders/producer.json", '{"version": "1"}')
        s3_store.put_file("orders/producer.json", '{"version": "2"}')

        assert s3_store.get_file("orders/producer.json") == '{"version": "2"}'

    def test_delete_file_removes_the_object(self, s3_store: S3ContractStore) -> None:
        s3_store.put_file("orders/producer.json", "{}")

        s3_store.delete_file("orders/producer.json")

        assert s3_store.get_file("orders/producer.json") is None

    def test_raises_contract_store_error_when_the_bucket_does_not_exist(self) -> None:
        store = S3ContractStore(bucket="no-such-bucket-for-sentinel", prefix="contract_tests")

        with pytest.raises(ContractStoreError) as exc_info:
            store.list_files("")

        assert str(exc_info.value).startswith(
            "S3 list of s3://no-such-bucket-for-sentinel/contract_tests/ failed: "
            "An error occurred (NoSuchBucket)"
        )
