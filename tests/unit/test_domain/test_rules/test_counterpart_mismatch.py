from contract_warden.domain.participant import Role
from contract_warden.domain.rules.counterpart_mismatch import check_counterpart_mismatch
from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from tests.helpers import create_schema

_PRODUCER = create_schema(role=Role.PRODUCER)
_CONSUMER = create_schema(role=Role.CONSUMER)


class TestCheckCounterpartMismatch:
    def test_warns_when_there_are_only_producers(self) -> None:
        message = "Topic 'orders' has 2 producer(s) but no matching consumer."

        assert check_counterpart_mismatch([_PRODUCER, _PRODUCER], []) == Violation(
            RuleName.COUNTERPART_MISMATCH, Severity.WARNING, "", message
        )

    def test_warns_when_there_are_only_consumers(self) -> None:
        message = "Topic 'orders' has 1 consumer(s) but no matching producer."

        assert check_counterpart_mismatch([], [_CONSUMER]) == Violation(
            RuleName.COUNTERPART_MISMATCH, Severity.WARNING, "", message
        )

    def test_passes_when_both_sides_exist(self) -> None:
        assert check_counterpart_mismatch([_PRODUCER], [_CONSUMER]) is None
