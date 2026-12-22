import json

from contract_warden.adapters.contract_store import ContractStore
from contract_warden.domain.participant import Role
from contract_warden.domain.schema import (
    ContractField,
    ContractSchema,
    FieldType,
    UnknownFieldBehaviour,
)


class InMemoryStore(ContractStore):
    """A dict of files. Writing or deleting a key in ``failing_keys`` raises."""

    def __init__(self, *schemas: ContractSchema) -> None:
        self.files: dict[str, str] = {}
        self.failing_keys: list[str] = []
        for schema in schemas:
            self.files[schema.to_store_key()] = json.dumps(schema.to_dict(), sort_keys=True)

    def get_file(self, key: str) -> str | None:
        return self.files.get(key)

    def put_file(self, key: str, content: str) -> None:
        if key in self.failing_keys:
            raise OSError("access denied")
        self.files[key] = content

    def list_files(self) -> list[str]:
        return list(self.files)

    def delete_file(self, key: str) -> None:
        if key in self.failing_keys:
            raise OSError("access denied")
        del self.files[key]


def create_schema(
    fields: dict[str, ContractField] | None = None,
    *,
    topic: str = "orders",
    message_type: str | None = None,
    role: Role = Role.PRODUCER,
    repository: str = "test-repo",
    class_name: str = "OrderSchema",
    unknown: UnknownFieldBehaviour = UnknownFieldBehaviour.FORBID,
) -> ContractSchema:
    payload = ContractField(FieldType.OBJECT, fields=fields or {}, unknown=unknown)
    return ContractSchema(topic, message_type, role, repository, class_name, payload)
