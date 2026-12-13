from __future__ import annotations

from contract_sentinel.domain.participant import Role
from contract_sentinel.domain.rules.counterpart_mismatch import check_counterpart_mismatch
from tests.unit.helpers import create_schema


class TestCounterpartMismatch:
    def test_returns_empty_when_both_producers_and_consumers_exist(self) -> None:
        producers = [create_schema(role=Role.PRODUCER)]
        consumers = [create_schema(role=Role.CONSUMER)]

        assert check_counterpart_mismatch(producers, consumers) is None

    def test_returns_warning_when_only_consumers_exist(self) -> None:
        consumers = [create_schema(role=Role.CONSUMER, topic="orders")]

        violation = check_counterpart_mismatch([], consumers)

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "COUNTERPART_MISMATCH",
            "severity": "WARNING",
            "field_path": "",
            "producer": {},
            "consumer": {},
            "message": "Topic 'orders' has 1 consumer(s) but no matching producer.",
        }

    def test_returns_warning_when_only_producers_exist(self) -> None:
        producers = [
            create_schema(role=Role.PRODUCER, topic="orders"),
            create_schema(role=Role.PRODUCER, topic="orders"),
        ]

        violation = check_counterpart_mismatch(producers, [])

        assert violation is not None
        assert violation.to_dict() == {
            "rule": "COUNTERPART_MISMATCH",
            "severity": "WARNING",
            "field_path": "",
            "producer": {},
            "consumer": {},
            "message": "Topic 'orders' has 2 producer(s) but no matching consumer.",
        }

    def test_returns_empty_when_both_lists_are_empty(self) -> None:
        assert check_counterpart_mismatch([], []) is None
