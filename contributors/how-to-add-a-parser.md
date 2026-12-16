# How to add a schema parser

A parser turns a framework's schema class into a `ContractSchema`. It lives in
`contract_sentinel/adapters/schema_parsers/` and is the only place that imports the framework.

## 1. Write the parser

`contract_sentinel/adapters/schema_parsers/<framework>.py`:

```python
from __future__ import annotations

import my_framework  # an optional extra: factory.py imports this module lazily

from contract_sentinel.adapters.schema_parsers.parser import SchemaParser
from contract_sentinel.domain.participant import get_contract_meta
from contract_sentinel.domain.schema import (
    ContractField,
    ContractSchema,
    FieldType,
    UnknownFieldBehaviour,
)


class MyFrameworkParser(SchemaParser):
    def __init__(self, repository: str) -> None:
        self._repository = repository

    def parse(self, cls: type) -> ContractSchema:
        meta = get_contract_meta(cls)
        if meta is None:
            raise ValueError(f"{cls.__name__} is not decorated with @contract.")

        fields: dict[str, ContractField] = {}
        for wire_name, field in <fields that cross the wire for meta.role>:
            fields[wire_name] = ContractField(
                type=<FieldType of field>,
                is_required=<bool>,
                is_nullable=<bool>,
            )

        return ContractSchema(
            topic=meta.topic,
            role=meta.role,
            repository=self._repository,
            class_name=cls.__name__,
            payload=ContractField(FieldType.OBJECT, fields=fields, unknown=<UnknownFieldBehaviour>),
        )
```

Producers list only fields they send, consumers only fields they read. Nested objects use `fields`,
arrays `items`, maps `values`; datetimes, dates and times carry a `TemporalFormat`. Give a field
with no JSON type `FieldType.ANY`, logging a warning, rather than guessing or dropping it.
`MarshmallowParser` is the full example.

## 2. Register it

- `domain/framework.py`: add a `Framework` member and make `detect_framework()` return it for the
  framework's base classes.
- `factory.py`: add a `case` to `get_parser()` that imports the parser lazily and turns an
  `ImportError` into `MissingDependencyError`, like the Marshmallow branch.
- `pyproject.toml`: add the package as an optional extra and to `all`.

## 3. Test it

`tests/unit/test_adapters/test_schema_parsers/test_<framework>.py`, against real schema classes, no
mocks. Compare the serialised payload, as `test_marshmallow.py` does:

```python
def test_parses_a_required_integer(self) -> None:
    @contract(topic="orders", role=Role.PRODUCER)
    class OrderSchema(MyFrameworkModel):
        id: int

    payload = MyFrameworkParser(repository="svc").parse(OrderSchema).to_dict()["payload"]

    assert payload["fields"] == {"id": {"type": "integer", "is_required": True}}
```

Then run `just check`.
