from contract_warden.domain.participant import Role
from contract_warden.domain.rules.counterpart_mismatch import check_counterpart_mismatch
from contract_warden.domain.rules.rule import RuleName
from contract_warden.domain.rules.violation import Severity, Violation
from tests.helpers import create_schema

_PRODUCER = create_schema(role=Role.PRODUCER)
_CONSUMER = create_schema(role=Role.CONSUMER)


class TestCheckCounterpartMismatch:
    def test_warns_when_there_are_only_producers(self) -> None:
        assert check_counterpart_mismatch([_PRODUCER, _PRODUCER], []) == Violation(
            rule=RuleName.COUNTERPART_MISMATCH,
            severity=Severity.WARNING,
            field_path="",
            message="Topic 'orders' has 2 producer(s) but no matching consumer.",
        )

    def test_warns_when_there_are_only_consumers(self) -> None:
        assert check_counterpart_mismatch([], [_CONSUMER]) == Violation(
            rule=RuleName.COUNTERPART_MISMATCH,
            severity=Severity.WARNING,
            field_path="",
            message="Topic 'orders' has 1 consumer(s) but no matching producer.",
        )

    def test_names_the_message_type(self) -> None:
        producer = create_schema(message_type="OrderCreated")

        violation = check_counterpart_mismatch([producer], [])

        assert violation is not None
        assert violation.message == (
            "Message type 'OrderCreated' on topic 'orders' has 1 producer(s)"
            " but no matching consumer."
        )

    def test_passes_when_both_sides_exist(self) -> None:
        assert check_counterpart_mismatch([_PRODUCER], [_CONSUMER]) is None
