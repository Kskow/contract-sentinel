import pytest

from contract_sentinel.domain.participant import ContractMeta, Role, contract, get_contract_meta


class TestContract:
    def test_marks_a_class_with_its_topic_and_role(self) -> None:
        @contract(topic="orders", role=Role.PRODUCER)
        class OrderSchema:
            pass

        assert get_contract_meta(OrderSchema) == ContractMeta("orders", Role.PRODUCER)

    def test_does_not_mark_a_subclass(self) -> None:
        @contract(topic="orders", role=Role.PRODUCER)
        class OrderSchema:
            pass

        class InternalOrderSchema(OrderSchema):
            pass

        assert get_contract_meta(InternalOrderSchema) is None

    @pytest.mark.parametrize("topic", ["", "/orders", "orders/", "orders//created"])
    def test_rejects_a_topic_with_an_empty_segment(self, topic: str) -> None:
        with pytest.raises(ValueError, match="must be non-empty"):
            contract(topic=topic, role=Role.PRODUCER)
