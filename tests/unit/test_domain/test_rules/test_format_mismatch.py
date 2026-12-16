from __future__ import annotations

import pytest

from contract_sentinel.domain.rules.format_mismatch import check_format_mismatch
from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import (
    ContractField,
    FieldType,
    TemporalFormat,
    TemporalKind,
    Timezone,
)
from tests.helpers import create_field


def _temporal(
    data_format: str = "iso",
    timezone: Timezone | None = None,
    kind: TemporalKind = TemporalKind.DATETIME,
    type: FieldType = FieldType.STRING,
) -> ContractField:
    return create_field(type, temporal=TemporalFormat(kind, data_format, timezone))


def _violation(
    producer: ContractField,
    consumer: ContractField,
    message: str,
    producer_fix: str = "",
    consumer_fix: str = "",
    severity: Severity = Severity.CRITICAL,
) -> Violation:
    assert producer.temporal is not None
    assert consumer.temporal is not None
    return Violation(
        rule=RuleName.FORMAT_MISMATCH,
        severity=severity,
        field_path="created_at",
        producer={"temporal": producer.temporal.to_dict()},
        consumer={"temporal": consumer.temporal.to_dict()},
        message=message,
        producer_fix=producer_fix,
        consumer_fix=consumer_fix,
    )


class TestCheckFormatMismatch:
    @pytest.mark.parametrize(
        ("producer", "consumer"),
        [
            (create_field(), _temporal()),
            (_temporal(), create_field()),
            (_temporal("timestamp", type=FieldType.NUMBER), _temporal()),
        ],
        ids=["producer_not_temporal", "consumer_not_temporal", "type_mismatch"],
    )
    def test_returns_none_when_not_both_temporal_fields_of_one_type(
        self, producer: ContractField, consumer: ContractField
    ) -> None:
        assert check_format_mismatch("created_at", producer, consumer) is None

    @pytest.mark.parametrize(
        ("producer", "consumer"),
        [
            (_temporal(), _temporal()),
            (_temporal(timezone=Timezone.AWARE), _temporal(timezone=Timezone.AWARE)),
            (_temporal(timezone=Timezone.NAIVE), _temporal(timezone=Timezone.NAIVE)),
            (_temporal("rfc"), _temporal("rfc")),
            (_temporal("%d/%m/%Y %H:%M"), _temporal("%d/%m/%Y %H:%M")),
            # An ISO-shaped pattern is read as ISO 8601, whatever awareness the value has.
            (_temporal("%Y-%m-%dT%H:%M:%S+00:00"), _temporal()),
            (_temporal("%Y-%m-%dT%H:%M:%SZ"), _temporal(timezone=Timezone.AWARE)),
            (_temporal(kind=TemporalKind.DATE), _temporal(kind=TemporalKind.DATE)),
            (_temporal(kind=TemporalKind.TIME), _temporal(kind=TemporalKind.TIME)),
            (_temporal("%Y-%m-%d", kind=TemporalKind.DATE), _temporal(kind=TemporalKind.DATE)),
            (_temporal(kind=TemporalKind.DATE), _temporal("%Y-%m-%d", kind=TemporalKind.DATE)),
            (_temporal("%H", kind=TemporalKind.TIME), _temporal("%H", kind=TemporalKind.TIME)),
            (
                _temporal("timestamp", type=FieldType.NUMBER),
                _temporal("timestamp", type=FieldType.NUMBER),
            ),
        ],
    )
    def test_returns_none_when_consumer_reads_every_value_producer_sends(
        self, producer: ContractField, consumer: ContractField
    ) -> None:
        assert check_format_mismatch("created_at", producer, consumer) is None

    def test_fails_when_consumer_pattern_misses_the_microseconds_producer_may_send(self) -> None:
        producer, consumer = _temporal(), _temporal("%Y-%m-%dT%H:%M:%S")

        assert check_format_mismatch("created_at", producer, consumer) == _violation(
            producer,
            consumer,
            message=(
                "Field 'created_at' is sent as ISO 8601 datetimes, but Consumer reads datetimes"
                " in format '%Y-%m-%dT%H:%M:%S' and cannot parse '2026-12-16T09:05:07.123456'."
            ),
            producer_fix="Send field 'created_at' as datetimes in format '%Y-%m-%dT%H:%M:%S'.",
            consumer_fix="Read field 'created_at' as ISO 8601 datetimes.",
        )

    def test_fails_when_consumer_reads_rfc_and_producer_sends_iso(self) -> None:
        producer, consumer = _temporal(), _temporal("rfc")

        assert check_format_mismatch("created_at", producer, consumer) == _violation(
            producer,
            consumer,
            message=(
                "Field 'created_at' is sent as ISO 8601 datetimes, but Consumer reads RFC 822"
                " datetimes and cannot parse '2026-12-16T09:05:07'."
            ),
            producer_fix="Send field 'created_at' as RFC 822 datetimes.",
            consumer_fix="Read field 'created_at' as ISO 8601 datetimes.",
        )

    def test_fails_when_patterns_swap_day_and_month(self) -> None:
        producer = _temporal("%d/%m/%Y", kind=TemporalKind.DATE)
        consumer = _temporal("%m/%d/%Y", kind=TemporalKind.DATE)

        assert check_format_mismatch("created_at", producer, consumer) == _violation(
            producer,
            consumer,
            message=(
                "Field 'created_at' is sent as dates in format '%d/%m/%Y', but Consumer reads"
                " dates in format '%m/%d/%Y' and cannot parse '16/12/2026'."
            ),
            producer_fix="Send field 'created_at' as dates in format '%m/%d/%Y'.",
            consumer_fix="Read field 'created_at' as dates in format '%d/%m/%Y'.",
        )

    @pytest.mark.parametrize(
        ("producer_kind", "consumer_kind", "value"),
        [
            (TemporalKind.DATE, TemporalKind.DATETIME, "2026-12-16"),
            (TemporalKind.DATETIME, TemporalKind.DATE, "2026-12-16T09:05:07"),
        ],
    )
    def test_fails_when_iso_kinds_differ(
        self, producer_kind: TemporalKind, consumer_kind: TemporalKind, value: str
    ) -> None:
        producer, consumer = _temporal(kind=producer_kind), _temporal(kind=consumer_kind)

        violation = check_format_mismatch("created_at", producer, consumer)

        assert violation is not None
        assert violation.severity is Severity.CRITICAL
        assert f"cannot parse '{value}'" in violation.message

    def test_fails_when_consumer_rejects_the_aware_datetimes_producer_sends(self) -> None:
        producer = _temporal("%Y-%m-%dT%H:%M:%S+00:00")
        consumer = _temporal(timezone=Timezone.NAIVE)

        assert check_format_mismatch("created_at", producer, consumer) == _violation(
            producer,
            consumer,
            message=(
                "Field 'created_at' is sent as datetimes in format '%Y-%m-%dT%H:%M:%S+00:00',"
                " but Consumer rejects timezone-aware datetimes like '2026-12-16T09:05:07+00:00'."
            ),
            producer_fix="Send naive datetimes in field 'created_at', without a UTC offset.",
            consumer_fix="Accept timezone-aware datetimes in field 'created_at'.",
        )

    def test_fails_when_consumer_requires_aware_datetimes_and_producer_sends_naive(self) -> None:
        producer = _temporal(timezone=Timezone.NAIVE)
        consumer = _temporal(timezone=Timezone.AWARE)

        assert check_format_mismatch("created_at", producer, consumer) == _violation(
            producer,
            consumer,
            message=(
                "Field 'created_at' is sent as ISO 8601 datetimes, but Consumer rejects naive"
                " datetimes like '2026-12-16T09:05:07'."
            ),
            producer_fix=(
                "Send timezone-aware datetimes in field 'created_at', with a UTC offset."
            ),
            consumer_fix="Accept naive datetimes in field 'created_at'.",
        )

    def test_warns_when_consumer_reads_only_one_awareness_and_producer_declares_neither(
        self,
    ) -> None:
        producer, consumer = _temporal(), _temporal(timezone=Timezone.NAIVE)

        assert check_format_mismatch("created_at", producer, consumer) == _violation(
            producer,
            consumer,
            message=(
                "Field 'created_at' may be sent as naive or timezone-aware datetimes, but"
                " Consumer rejects timezone-aware datetimes like '2026-12-16T09:05:07+00:00'."
            ),
            severity=Severity.WARNING,
        )

    def test_fails_when_timestamp_units_differ(self) -> None:
        producer = _temporal("timestamp", type=FieldType.NUMBER)
        consumer = _temporal("timestamp_ms", type=FieldType.NUMBER)

        assert check_format_mismatch("created_at", producer, consumer) == _violation(
            producer,
            consumer,
            message=(
                "Field 'created_at' is sent as POSIX timestamps in seconds, but Consumer reads"
                " POSIX timestamps in milliseconds."
            ),
            producer_fix="Send field 'created_at' as POSIX timestamps in milliseconds.",
            consumer_fix="Read field 'created_at' as POSIX timestamps in seconds.",
        )
