from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    PRODUCER = "producer"
    CONSUMER = "consumer"


@dataclass(frozen=True)
class ContractMeta:
    """What ``@contract`` attaches to a class."""

    topic: str
    role: Role
    message_type: str | None = None


def contract[T](
    topic: str, role: Role, message_type: str | None = None
) -> Callable[[type[T]], type[T]]:
    """Mark a schema class as a contract: ``@contract(topic="orders", role=Role.PRODUCER)``.

    On a topic with several message types, only schemas of the same *message_type* are compared.
    A schema without one is compared with every type.
    """
    if "" in topic.split("/"):
        raise ValueError(f"@contract topic {topic!r} must be non-empty and have no empty segments.")

    def mark(cls: type[T]) -> type[T]:
        cls.__contract__ = ContractMeta(topic, Role(role), message_type)  # ty: ignore[missing-attribute]
        return cls

    return mark


def get_contract_meta(cls: type) -> ContractMeta | None:
    """Return what ``@contract`` set on *cls* itself; a subclass must be decorated too."""
    return vars(cls).get("__contract__")
