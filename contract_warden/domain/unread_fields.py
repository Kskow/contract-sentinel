from contract_warden.domain.schema import ContractField, UnknownFieldBehaviour


def find_unread_fields(
    producer: ContractField, consumers: list[ContractField], prefix: str = ""
) -> list[str]:
    """Return the producer fields that no consumer declares.

    Returns nothing without a consumer, or when one of them may read fields it does not declare.
    """
    declared_fields = []
    for consumer in consumers:
        if consumer.fields is None or consumer.unknown is UnknownFieldBehaviour.ALLOW:
            return []
        declared_fields.append(consumer.fields)
    if not declared_fields:
        return []

    unread_fields = []
    for name, field in (producer.fields or {}).items():
        path = f"{prefix}{name}"
        readers = [fields[name] for fields in declared_fields if name in fields]
        if not readers:
            unread_fields.append(path)
        elif field.items is not None:
            items = [reader.items or reader for reader in readers]
            unread_fields += find_unread_fields(field.items, items, f"{path}[].")
        else:
            unread_fields += find_unread_fields(field, readers, f"{path}.")
    return unread_fields
