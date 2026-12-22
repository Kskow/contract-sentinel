import pytest

from contract_warden.domain.schema import ContractField, FieldType, UnknownFieldBehaviour
from contract_warden.domain.unread_fields import find_unread_fields

_STRING = ContractField(FieldType.STRING)


def _object(
    unknown: UnknownFieldBehaviour = UnknownFieldBehaviour.IGNORE, **fields: ContractField
) -> ContractField:
    return ContractField(FieldType.OBJECT, fields=fields, unknown=unknown)


def _array(items: ContractField) -> ContractField:
    return ContractField(FieldType.ARRAY, items=items)


class TestFindUnreadFields:
    def test_returns_the_fields_that_no_consumer_declares(self) -> None:
        producer = _object(id=_STRING, amount=_STRING, note=_STRING, phone=_STRING)
        consumers = [_object(id=_STRING, amount=_STRING), _object(id=_STRING, note=_STRING)]

        assert find_unread_fields(producer, consumers) == ["phone"]

    def test_looks_into_nested_objects_and_lists(self) -> None:
        producer = _object(
            customer=_object(name=_STRING, phone=_STRING),
            lines=_array(_object(sku=_STRING, colour=_STRING)),
        )
        consumer = _object(customer=_object(name=_STRING), lines=_array(_object(sku=_STRING)))

        assert find_unread_fields(producer, [consumer]) == ["customer.phone", "lines[].colour"]

    def test_returns_nothing_without_a_consumer(self) -> None:
        assert find_unread_fields(_object(id=_STRING), []) == []

    @pytest.mark.parametrize(
        "customer",
        [
            _object(UnknownFieldBehaviour.ALLOW, name=_STRING),
            ContractField(FieldType.OBJECT),
            ContractField(FieldType.ANY),
        ],
    )
    def test_returns_nothing_when_a_consumer_may_read_undeclared_fields(
        self, customer: ContractField
    ) -> None:
        producer = _object(customer=_object(name=_STRING, phone=_STRING))
        consumers = [_object(customer=_object(name=_STRING)), _object(customer=customer)]

        assert find_unread_fields(producer, consumers) == []
