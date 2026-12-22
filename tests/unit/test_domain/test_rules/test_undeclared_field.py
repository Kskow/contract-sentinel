import pytest

from contract_warden.domain.rules.rule import RuleName
from contract_warden.domain.rules.undeclared_field import check_undeclared_field
from contract_warden.domain.rules.violation import Severity, Violation
from contract_warden.domain.schema import UnknownFieldBehaviour


class TestCheckUndeclaredField:
    def test_fails_when_consumer_forbids_unknown_fields(self) -> None:
        assert check_undeclared_field("extra", UnknownFieldBehaviour.FORBID) == Violation(
            rule=RuleName.UNDECLARED_FIELD,
            severity=Severity.CRITICAL,
            field_path="extra",
            message=(
                "Field 'extra' is sent by Producer but is not declared"
                " in Consumer (unknown=forbid)."
            ),
        )

    @pytest.mark.parametrize(
        "unknown", [UnknownFieldBehaviour.IGNORE, UnknownFieldBehaviour.ALLOW, None]
    )
    def test_passes_when_consumer_tolerates_unknown_fields(
        self, unknown: UnknownFieldBehaviour | None
    ) -> None:
        assert check_undeclared_field("extra", unknown) is None
