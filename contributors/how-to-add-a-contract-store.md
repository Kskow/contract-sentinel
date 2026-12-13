# How to add a contract store

A store reads and writes contract files. It lives in `contract_sentinel/adapters/` and is the only
place that imports a cloud SDK.

## 1. Write the store

`contract_sentinel/adapters/<provider>_contract_store.py`:

```python
from __future__ import annotations

from contract_sentinel.adapters.contract_store import ContractStore


class MyProviderContractStore(ContractStore):
    def __init__(self, bucket: str, prefix: str) -> None:
        import my_provider_sdk  # lazy: the SDK is an optional extra

        self._bucket = bucket
        self._prefix = prefix
        self._client = my_provider_sdk.Client()

    def get_file(self, key: str) -> str | None: ...
    def put_file(self, key: str, content: str) -> None: ...
    def list_files(self, prefix: str) -> list[str]: ...
    def delete_file(self, key: str) -> None: ...
```

Rules every store follows:

- Keys in and out are relative; the store adds its own prefix.
- `get_file` returns `None` for a missing key; `delete_file` on a missing key does nothing.
- `list_files` returns every key under the prefix, in any order.
- SDK failures (credentials, missing bucket, denied request) are raised as `ContractStoreError`, so
  the CLI prints one line instead of a traceback. `S3ContractStore` shows how.

## 2. Register it

- `config.py`: add a `StoreBackend` member. Its value is what users set as `store` /
  `SENTINEL_STORE`; `Config.load()` rejects anything else.
- `factory.py`: add a `case` to `get_store()` that imports the store lazily and turns an
  `ImportError` into `MissingDependencyError`, like the S3 branch.
- `pyproject.toml`: add the SDK as an optional extra and to `all`.

## 3. Test it

`tests/integration/test_adapters/test_<provider>_store.py`, against a real or emulated endpoint.
Cover each method, including the missing-key cases and an unreachable bucket raising
`ContractStoreError`; `test_contract_store.py` is the template.

Then run `just check`.
