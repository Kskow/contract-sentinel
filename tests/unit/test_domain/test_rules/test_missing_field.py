from contract_sentinel.domain.rules.missing_field import check_missing_field
from tests.unit.helpers import create_field


class TestMissingField:
    def test_returns_violation_when_consumer_requires_field_absent_from_producer(self) -> None:
        consumer = create_field()

        violation = check_missing_field("field", consumer)

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "MISSING_FIELD",
            "severity": "CRITICAL",
            "field_path": "field",
            "producer": {"exists": False},
            "consumer": {"is_required": True},
            "message": "Field 'field' is missing in Producer but required in Consumer.",
        }

    def test_returns_empty_when_consumer_is_not_required(self) -> None:
        consumer = create_field(is_required=False)

        assert check_missing_field("field", consumer) is None

    def test_violation_carries_fix_for_each_side(self) -> None:
        violation = check_missing_field("email", create_field(is_required=True))

        assert violation is not None
        assert violation.producer_fix == "Add 'email' as a required field."
        assert violation.consumer_fix == (
            "Add a 'load_default' to field 'email', or mark it as not required."
        )
