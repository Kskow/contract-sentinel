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


def _temporal(
    data_format: str = "iso",
    kind: TemporalKind = TemporalKind.DATETIME,
    timezone: Timezone | None = None,
) -> ContractField:
    return ContractField(FieldType.STRING, temporal=TemporalFormat(kind, data_format, timezone))


_NAIVE = _temporal(timezone=Timezone.NAIVE)
_AWARE = _temporal(timezone=Timezone.AWARE)
_TIMESTAMP = ContractField(
    FieldType.NUMBER, temporal=TemporalFormat(TemporalKind.DATETIME, "timestamp")
)
_TIMESTAMP_MS = ContractField(
    FieldType.NUMBER, temporal=TemporalFormat(TemporalKind.DATETIME, "timestamp_ms")
)


class TestCompatibleFormats:
    @pytest.mark.parametrize(
        "field",
        [
            _temporal(),
            _temporal("rfc"),
            _temporal("%d/%m/%Y"),
            _temporal(kind=TemporalKind.DATE),
            _temporal(kind=TemporalKind.TIME),
            _NAIVE,
            _AWARE,
            _TIMESTAMP,
        ],
    )
    def test_passes_when_both_sides_use_the_same_format(self, field: ContractField) -> None:
        assert check_format_mismatch("created_at", field, field) is None

    def test_passes_when_a_pattern_writes_iso(self) -> None:
        producer = _temporal("%Y-%m-%dT%H:%M:%S+00:00")

        assert check_format_mismatch("created_at", producer, _AWARE) is None

    def test_ignores_a_field_that_is_not_temporal_on_both_sides(self) -> None:
        text = ContractField(FieldType.STRING)

        assert check_format_mismatch("created_at", _temporal(), text) is None
        assert check_format_mismatch("created_at", text, _temporal()) is None

    def test_leaves_different_types_to_the_type_rule(self) -> None:
        assert check_format_mismatch("created_at", _TIMESTAMP, _temporal()) is None


class TestUnreadableFormats:
    def test_fails_when_consumer_pattern_cannot_read_microseconds(self) -> None:
        consumer = _temporal("%Y-%m-%dT%H:%M:%S")

        assert check_format_mismatch("created_at", _temporal(), consumer) == Violation(
            rule=RuleName.FORMAT_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="created_at",
            message=(
                "Field 'created_at' is sent as ISO 8601 datetimes, but Consumer reads datetimes"
                " in format '%Y-%m-%dT%H:%M:%S' and cannot parse '2026-12-16T09:05:07.123456'."
            ),
            producer_fix="Send field 'created_at' as datetimes in format '%Y-%m-%dT%H:%M:%S'.",
            consumer_fix="Read field 'created_at' as ISO 8601 datetimes.",
        )

    @pytest.mark.parametrize(
        ("producer", "consumer", "value"),
        [
            (_temporal(), _temporal("rfc"), "2026-12-16T09:05:07"),
            (_temporal("%d/%m/%Y"), _temporal("%m/%d/%Y"), "16/12/2026"),
            (_temporal("%Y%m%dT%H%M%S"), _temporal(), "20261216T090507"),
            (_temporal(kind=TemporalKind.DATE), _temporal(), "2026-12-16"),
            (_temporal(), _temporal(kind=TemporalKind.DATE), "2026-12-16T09:05:07"),
        ],
    )
    def test_names_the_value_consumer_cannot_parse(
        self, producer: ContractField, consumer: ContractField, value: str
    ) -> None:
        violation = check_format_mismatch("created_at", producer, consumer)

        assert violation is not None
        assert violation.severity is Severity.CRITICAL
        assert f"cannot parse '{value}'" in violation.message

    def test_describes_rfc_datetimes(self) -> None:
        violation = check_format_mismatch("created_at", _temporal("rfc"), _temporal())

        assert violation is not None
        assert violation.message == (
            "Field 'created_at' is sent as RFC 822 datetimes, but Consumer reads ISO 8601 datetimes"
            " and cannot parse 'Wed, 16 Dec 2026 09:05:07 -0000'."
        )

    def test_fails_when_timestamp_units_differ(self) -> None:
        assert check_format_mismatch("created_at", _TIMESTAMP, _TIMESTAMP_MS) == Violation(
            rule=RuleName.FORMAT_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="created_at",
            message=(
                "Field 'created_at' is sent as POSIX timestamps in seconds, but Consumer reads"
                " POSIX timestamps in milliseconds."
            ),
            producer_fix="Send field 'created_at' as POSIX timestamps in milliseconds.",
            consumer_fix="Read field 'created_at' as POSIX timestamps in seconds.",
        )


class TestTimezones:
    def test_fails_when_producer_sends_naive_and_consumer_reads_aware_datetimes(self) -> None:
        assert check_format_mismatch("created_at", _NAIVE, _AWARE) == Violation(
            rule=RuleName.FORMAT_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="created_at",
            message=(
                "Field 'created_at' is sent as ISO 8601 datetimes, but Consumer rejects naive"
                " datetimes like '2026-12-16T09:05:07'."
            ),
            producer_fix="Send timezone-aware datetimes in field 'created_at', with a UTC offset.",
            consumer_fix="Accept naive datetimes in field 'created_at'.",
        )

    def test_fails_when_producer_sends_aware_and_consumer_reads_naive_datetimes(self) -> None:
        assert check_format_mismatch("created_at", _AWARE, _NAIVE) == Violation(
            rule=RuleName.FORMAT_MISMATCH,
            severity=Severity.CRITICAL,
            field_path="created_at",
            message=(
                "Field 'created_at' is sent as ISO 8601 datetimes, but Consumer rejects"
                " timezone-aware datetimes like '2026-12-16T09:05:07+00:00'."
            ),
            producer_fix="Send naive datetimes in field 'created_at', without a UTC offset.",
            consumer_fix="Accept timezone-aware datetimes in field 'created_at'.",
        )

    def test_warns_when_producer_may_send_datetimes_consumer_rejects(self) -> None:
        assert check_format_mismatch("created_at", _temporal(), _NAIVE) == Violation(
            rule=RuleName.FORMAT_MISMATCH,
            severity=Severity.WARNING,
            field_path="created_at",
            message=(
                "Field 'created_at' may be sent as naive or timezone-aware datetimes, but"
                " Consumer rejects timezone-aware datetimes like '2026-12-16T09:05:07+00:00'."
            ),
        )
