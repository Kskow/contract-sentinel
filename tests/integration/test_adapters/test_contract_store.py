import pytest

from contract_warden.adapters.contract_store import S3ContractStore
from contract_warden.domain.errors import ContractStoreError


class TestS3ContractStore:
    def test_put_file_overwrites_a_file(self, s3_store: S3ContractStore) -> None:
        s3_store.put_file("orders.json", "old")
        s3_store.put_file("orders.json", "new")

        assert s3_store.get_file("orders.json") == "new"

    def test_get_file_returns_none_for_a_missing_key(self, s3_store: S3ContractStore) -> None:
        assert s3_store.get_file("missing.json") is None

    def test_list_files_returns_only_keys_under_the_prefix_of_the_store(
        self, s3_store: S3ContractStore, s3_bucket: str
    ) -> None:
        s3_store.put_file("orders/producer.json", "{}")
        S3ContractStore(s3_bucket, "contract_tests_v2").put_file("other.json", "{}")

        assert s3_store.list_files() == ["orders/producer.json"]

    def test_delete_file_removes_a_file(self, s3_store: S3ContractStore) -> None:
        s3_store.put_file("orders.json", "{}")

        s3_store.delete_file("orders.json")

        assert s3_store.list_files() == []

    def test_an_aws_error_becomes_a_contract_store_error(self) -> None:
        store = S3ContractStore("no-such-bucket-for-contract-warden", "contract_tests")

        with pytest.raises(ContractStoreError) as error:
            store.list_files()

        assert str(error.value).startswith(
            "S3 list of s3://no-such-bucket-for-contract-warden/contract_tests/ failed: "
            "An error occurred (NoSuchBucket)"
        )
