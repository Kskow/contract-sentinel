from contract_sentinel.domain.rules.undeclared_field import check_undeclared_field
from contract_sentinel.domain.schema import UnknownFieldBehaviour


class TestUndeclaredField:
    def test_returns_violation_when_consumer_forbids_unknowns(self) -> None:
        violation = check_undeclared_field("extra", UnknownFieldBehaviour.FORBID)

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "UNDECLARED_FIELD",
            "severity": "CRITICAL",
            "field_path": "extra",
            "producer": {"exists": True},
            "consumer": {"exists": False, "unknown": "forbid"},
            "message": (
                "Field 'extra' is sent by Producer but is not declared"
                " in Consumer (unknown=forbid)."
            ),
        }

    def test_returns_empty_when_consumer_ignores_unknowns(self) -> None:
        assert check_undeclared_field("extra", UnknownFieldBehaviour.IGNORE) is None

    def test_returns_empty_when_consumer_allows_unknowns(self) -> None:
        assert check_undeclared_field("extra", UnknownFieldBehaviour.ALLOW) is None

    def test_returns_empty_when_unknown_is_none(self) -> None:
        assert check_undeclared_field("extra", None) is None

    def test_violation_carries_fix_for_each_side(self) -> None:
        violation = check_undeclared_field("extra_field", UnknownFieldBehaviour.FORBID)

        assert violation is not None
        assert violation.producer_fix == (
            "Remove field 'extra_field' from your schema,"
            " or rename it to match a field declared in the consumer."
        )
        assert violation.consumer_fix == (
            "Declare field 'extra_field' in your schema,"
            " or change the unknown field policy from 'forbid' to 'ignore' or 'allow'."
        )
