import pytest

from contract_sentinel.domain.participant import ContractMeta, Role, contract, get_contract_meta


class TestContract:
    @pytest.mark.parametrize("topic", ["", "/orders", "orders/", "orders//created"])
    def test_contract_rejects_a_topic_with_an_empty_segment(self, topic: str) -> None:
        with pytest.raises(ValueError, match="must be non-empty"):
            contract(topic=topic, role=Role.PRODUCER)

    def test_contract_attaches_metadata_correctly(self) -> None:
        topic = "orders.created"
        role = Role.PRODUCER

        @contract(topic=topic, role=role)
        class MySchema:
            pass

        assert get_contract_meta(MySchema) == ContractMeta(topic=topic, role=role)

    def test_contract_does_not_affect_other_attributes(self) -> None:
        topic = "orders.created"
        role = Role.CONSUMER

        @contract(topic=topic, role=role)
        class MySchema:
            name = "OrderSchema"

        assert MySchema.name == "OrderSchema"
        assert hasattr(MySchema, "__contract__")


class TestGetContractMeta:
    def test_returns_none_for_an_undecorated_class(self) -> None:
        class Plain:
            pass

        assert get_contract_meta(Plain) is None

    def test_returns_none_for_an_undecorated_subclass_of_a_contract(self) -> None:
        @contract(topic="orders", role=Role.PRODUCER)
        class Base:
            pass

        class Child(Base):
            pass

        assert get_contract_meta(Child) is None

    def test_returns_the_subclass_own_metadata_when_it_is_decorated_too(self) -> None:
        @contract(topic="orders", role=Role.PRODUCER)
        class Base:
            pass

        @contract(topic="orders.v2", role=Role.CONSUMER)
        class Child(Base):
            pass

        assert get_contract_meta(Child) == ContractMeta(topic="orders.v2", role=Role.CONSUMER)
