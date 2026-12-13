from contract_sentinel.domain.rules.missing_field import check_missing_field
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from tests.unit.helpers import create_field


class TestMissingField:
    def test_returns_violation_when_consumer_requires_field_absent_from_producer(self) -> None:
        violation = check_missing_field("email", create_field(is_required=True))

        assert violation == Violation(
            rule=RuleName.MISSING_FIELD,
            severity=Severity.CRITICAL,
            field_path="email",
            producer={"exists": False},
            consumer={"is_required": True},
            message="Field 'email' is missing in Producer but required in Consumer.",
            producer_fix="Add 'email' as a required field.",
            consumer_fix="Give field 'email' a default value, or mark it as not required.",
        )

    def test_returns_none_when_consumer_does_not_require_the_field(self) -> None:
        assert check_missing_field("email", create_field(is_required=False)) is None
