import datetime as dt
import email.utils
import re

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import ContractField, TemporalFormat, TemporalKind, Timezone

_TIMESTAMP_UNITS = {"timestamp": "seconds", "timestamp_ms": "milliseconds"}

# Day 16 and hour 9 catch swapped days and months and unpadded numbers; microseconds and +02:00
# catch patterns that cannot carry them.
_NAIVE = dt.datetime(2026, 12, 16, 9, 5, 7)
_NAIVE_SAMPLES = [_NAIVE, _NAIVE.replace(microsecond=123456)]
_AWARE = _NAIVE.replace(tzinfo=dt.UTC)
_AWARE_PLUS_TWO_HOURS = _NAIVE.replace(tzinfo=dt.timezone(dt.timedelta(hours=2)))
_AWARE_SAMPLES = [_AWARE, _AWARE.replace(microsecond=123456), _AWARE_PLUS_TWO_HOURS]

# Python's fromisoformat() also reads shapes Marshmallow 3 rejects, such as 20261216.
_ISO_DATE = r"\d{4}-\d{2}-\d{2}"
_ISO_TIME = r"\d{2}:\d{2}(:\d{2}(\.\d+)?)?"
_ISO_OFFSET = r"(Z|[+-]\d{2}(:?\d{2})?)?"


def check_format_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the consumer cannot read samples written in the producer's format.

    Warns when the producer may send naive or aware datetimes and only one of them is read.
    """
    sent = producer.temporal
    read = consumer.temporal
    if sent is None or read is None or producer.type != consumer.type:
        return None

    severity = Severity.CRITICAL
    sent_as = f"is sent as {_describe(sent)}"
    producer_fix = f"Send field '{field_path}' as {_describe(read)}."
    consumer_fix = f"Read field '{field_path}' as {_describe(sent)}."

    if sent.format in _TIMESTAMP_UNITS:
        if sent.format == read.format:
            return None
        problem = f"Consumer reads {_describe(read)}"
    else:
        sample_groups = _sample_groups(sent)
        results = [_find_rejected_value(sent, read, samples) for samples in sample_groups]
        rejections = [rejection for rejection in results if rejection is not None]
        if not rejections:
            return None

        value, rejected_timezone = rejections[0]
        if rejected_timezone is Timezone.NAIVE:
            problem = f"Consumer rejects naive datetimes like '{value}'"
            producer_fix = (
                f"Send timezone-aware datetimes in field '{field_path}', with a UTC offset."
            )
            consumer_fix = f"Accept naive datetimes in field '{field_path}'."
        elif rejected_timezone is Timezone.AWARE:
            problem = f"Consumer rejects timezone-aware datetimes like '{value}'"
            producer_fix = f"Send naive datetimes in field '{field_path}', without a UTC offset."
            consumer_fix = f"Accept timezone-aware datetimes in field '{field_path}'."
        else:
            problem = f"Consumer reads {_describe(read)} and cannot parse '{value}'"

        if len(rejections) < len(sample_groups):
            severity = Severity.WARNING
            sent_as = "may be sent as naive or timezone-aware datetimes"
            producer_fix = ""
            consumer_fix = ""

    return Violation(
        rule=RuleName.FORMAT_MISMATCH,
        severity=severity,
        field_path=field_path,
        message=f"Field '{field_path}' {sent_as}, but {problem}.",
        producer_fix=producer_fix,
        consumer_fix=consumer_fix,
    )


def _sample_groups(sent: TemporalFormat) -> list[list[dt.datetime]]:
    """Return one group for each kind of timezone the producer may send."""
    if sent.kind is not TemporalKind.DATETIME or sent.timezone is Timezone.NAIVE:
        return [_NAIVE_SAMPLES]
    if sent.timezone is Timezone.AWARE:
        return [_AWARE_SAMPLES]
    return [_NAIVE_SAMPLES, _AWARE_SAMPLES]


def _find_rejected_value(
    sent: TemporalFormat, read: TemporalFormat, samples: list[dt.datetime]
) -> tuple[str, Timezone | None] | None:
    """Return the first value the consumer rejects, and its timezone if that is the reason."""
    for sample in samples:
        value = _write(sent, sample)
        try:
            parsed = _parse(read, value)
        except ValueError:
            return value, None
        if isinstance(parsed, dt.datetime) and read.timezone is not None:
            timezone = Timezone.NAIVE if parsed.utcoffset() is None else Timezone.AWARE
            if timezone is not read.timezone:
                return value, timezone
    return None


def _write(sent: TemporalFormat, sample: dt.datetime) -> str:
    value = _convert(sample, sent.kind)
    if sent.format == "iso":
        return value.isoformat()
    if sent.format == "rfc" and isinstance(value, dt.datetime):
        return email.utils.format_datetime(value)
    return value.strftime(sent.format)


def _parse(read: TemporalFormat, value: str) -> dt.datetime | dt.date | dt.time:
    if read.format == "iso":
        return _parse_iso(read.kind, value)
    if read.format == "rfc" and read.kind is TemporalKind.DATETIME:
        return email.utils.parsedate_to_datetime(value)
    return _convert(dt.datetime.strptime(value, read.format), read.kind)


def _parse_iso(kind: TemporalKind, value: str) -> dt.datetime | dt.date | dt.time:
    if kind is TemporalKind.DATE:
        pattern, parse = _ISO_DATE, dt.date.fromisoformat
    elif kind is TemporalKind.TIME:
        pattern, parse = _ISO_TIME, dt.time.fromisoformat
    else:
        pattern, parse = f"{_ISO_DATE}[T ]{_ISO_TIME}{_ISO_OFFSET}", dt.datetime.fromisoformat
    if not re.fullmatch(pattern, value):
        raise ValueError(f"{value!r} is not ISO 8601")
    return parse(value)


def _convert(value: dt.datetime, kind: TemporalKind) -> dt.datetime | dt.date | dt.time:
    if kind is TemporalKind.DATE:
        return value.date()
    if kind is TemporalKind.TIME:
        return value.time()
    return value


def _describe(temporal: TemporalFormat) -> str:
    if temporal.format in _TIMESTAMP_UNITS:
        return f"POSIX timestamps in {_TIMESTAMP_UNITS[temporal.format]}"
    if temporal.format == "iso":
        return f"ISO 8601 {temporal.kind}s"
    if temporal.format == "rfc" and temporal.kind is TemporalKind.DATETIME:
        return f"RFC 822 {temporal.kind}s"
    return f"{temporal.kind}s in format '{temporal.format}'"
