import pytest

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.undeclared_field import check_undeclared_field
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import UnknownFieldBehaviour


class TestUndeclaredField:
    def test_returns_violation_when_consumer_forbids_unknowns(self) -> None:
        violation = check_undeclared_field("extra", UnknownFieldBehaviour.FORBID)

        assert violation == Violation(
            rule=RuleName.UNDECLARED_FIELD,
            severity=Severity.CRITICAL,
            field_path="extra",
            producer={"exists": True},
            consumer={"exists": False, "unknown": "forbid"},
            message=(
                "Field 'extra' is sent by Producer but is not declared"
                " in Consumer (unknown=forbid)."
            ),
            producer_fix=(
                "Remove field 'extra' from your schema,"
                " or rename it to match a field declared in the consumer."
            ),
            consumer_fix=(
                "Declare field 'extra' in your schema,"
                " or change the unknown field policy from 'forbid' to 'ignore' or 'allow'."
            ),
        )

    @pytest.mark.parametrize(
        "unknown", [UnknownFieldBehaviour.IGNORE, UnknownFieldBehaviour.ALLOW, None]
    )
    def test_returns_none_when_consumer_tolerates_unknown_fields(
        self, unknown: UnknownFieldBehaviour | None
    ) -> None:
        assert check_undeclared_field("extra", unknown) is None
