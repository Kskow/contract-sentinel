from __future__ import annotations

from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.rules.counterpart_mismatch import check_counterpart_mismatch
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from tests.unit.helpers import create_schema


def _warning(message: str) -> Violation:
    return Violation(
        rule=RuleName.COUNTERPART_MISMATCH,
        severity=Severity.WARNING,
        field_path="",
        producer={},
        consumer={},
        message=message,
    )


class TestCounterpartMismatch:
    def test_returns_warning_when_only_consumers_exist(self) -> None:
        consumers = [create_schema(role=Role.CONSUMER)]

        assert check_counterpart_mismatch([], consumers) == _warning(
            "Topic 'orders' has 1 consumer(s) but no matching producer."
        )

    def test_returns_warning_when_only_producers_exist(self) -> None:
        producers = [create_schema(role=Role.PRODUCER), create_schema(role=Role.PRODUCER)]

        assert check_counterpart_mismatch(producers, []) == _warning(
            "Topic 'orders' has 2 producer(s) but no matching consumer."
        )

    def test_returns_none_when_both_sides_exist(self) -> None:
        producers = [create_schema(role=Role.PRODUCER)]
        consumers = [create_schema(role=Role.CONSUMER)]

        assert check_counterpart_mismatch(producers, consumers) is None

    def test_returns_none_when_topic_has_no_schemas(self) -> None:
        assert check_counterpart_mismatch([], []) is None
