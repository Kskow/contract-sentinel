import datetime as dt
import email.utils
import re

from contract_warden.domain.rules.violation import RuleName, Severity, Violation
from contract_warden.domain.schema import ContractField, TemporalFormat, TemporalKind, Timezone

_TIMESTAMP_UNITS = {"timestamp": "seconds", "timestamp_ms": "milliseconds"}

# Day 16 and hour 9 catch swapped days and months and unpadded numbers; microseconds and +02:00
# catch patterns that cannot carry them.
_NAIVE = dt.datetime(2026, 12, 16, 9, 5, 7)
_NAIVE_SAMPLES = [_NAIVE, _NAIVE.replace(microsecond=123456)]
_AWARE = _NAIVE.replace(tzinfo=dt.UTC)
_AWARE_PLUS_TWO_HOURS = _NAIVE.replace(tzinfo=dt.timezone(dt.timedelta(hours=2)))
_AWARE_SAMPLES = [_AWARE, _AWARE.replace(microsecond=123456), _AWARE_PLUS_TWO_HOURS]

# fromisoformat() alone would accept shapes Marshmallow 3 rejects, such as 20261216.
_ISO_DATE = r"\d{4}-\d{2}-\d{2}"
_ISO_TIME = r"\d{2}:\d{2}(:\d{2}(\.\d+)?)?"
_ISO_DATETIME = rf"{_ISO_DATE}[T ]{_ISO_TIME}(Z|[+-]\d{{2}}(:?\d{{2}})?)?"
_ISO_PARSERS = {
    TemporalKind.DATE: (_ISO_DATE, dt.date.fromisoformat),
    TemporalKind.TIME: (_ISO_TIME, dt.time.fromisoformat),
    TemporalKind.DATETIME: (_ISO_DATETIME, dt.datetime.fromisoformat),
}


def check_format_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the consumer cannot read samples written in the producer's format or timezone.

    A plain producer ``DateTime`` may send naive or aware datetimes, so both must be read.
    """
    sent, read = producer.temporal, consumer.temporal
    if sent is None or read is None or producer.type != consumer.type:
        return None

    sent_as = f"is sent as {_describe(sent)}"
    if sent.format in _TIMESTAMP_UNITS:
        if sent.format == read.format:
            return None
        rule, problem = RuleName.FORMAT_MISMATCH, f"Consumer reads {_describe(read)}"
    else:
        sample_groups = _sample_groups(sent)
        results = [_find_problem(sent, read, samples) for samples in sample_groups]
        problems = [result for result in results if result is not None]
        if not problems:
            return None
        rule, problem = problems[0]
        if len(problems) < len(sample_groups):
            rule = RuleName.TIMEZONE_MISMATCH
            sent_as = "may be sent as naive or timezone-aware datetimes"
    message = f"Field '{field_path}' {sent_as}, but {problem}."
    return Violation(rule, Severity.CRITICAL, field_path, message)


def _sample_groups(sent: TemporalFormat) -> list[list[dt.datetime]]:
    """Return one group for each kind of timezone the producer may send."""
    if sent.kind is not TemporalKind.DATETIME or sent.timezone is Timezone.NAIVE:
        return [_NAIVE_SAMPLES]
    if sent.timezone is Timezone.AWARE:
        return [_AWARE_SAMPLES]
    return [_NAIVE_SAMPLES, _AWARE_SAMPLES]


def _find_problem(
    sent: TemporalFormat, read: TemporalFormat, samples: list[dt.datetime]
) -> tuple[RuleName, str] | None:
    """Describe the first sample the consumer rejects, with the rule it breaks."""
    for sample in samples:
        value = _write(sent, sample)
        try:
            parsed = _parse(read, value)
        except ValueError:
            problem = f"Consumer reads {_describe(read)} and cannot parse '{value}'"
            return RuleName.FORMAT_MISMATCH, problem
        if isinstance(parsed, dt.datetime) and read.timezone is not None:
            is_naive = parsed.utcoffset() is None
            if is_naive is not (read.timezone is Timezone.NAIVE):
                kind = "naive" if is_naive else "timezone-aware"
                problem = f"Consumer rejects {kind} datetimes like '{value}'"
                return RuleName.TIMEZONE_MISMATCH, problem
    return None


def _write(sent: TemporalFormat, sample: dt.datetime) -> str:
    if sent.format == "rfc" and sent.kind is TemporalKind.DATETIME:
        return email.utils.format_datetime(sample)
    value: dt.datetime | dt.date | dt.time = sample
    if sent.kind is TemporalKind.DATE:
        value = sample.date()
    elif sent.kind is TemporalKind.TIME:
        value = sample.time()
    return value.isoformat() if sent.format == "iso" else value.strftime(sent.format)


def _parse(read: TemporalFormat, value: str) -> dt.datetime | dt.date | dt.time:
    if read.format == "iso":
        pattern, parse = _ISO_PARSERS[read.kind]
        if not re.fullmatch(pattern, value):
            raise ValueError(f"{value!r} is not ISO 8601")
        return parse(value)
    if read.format == "rfc" and read.kind is TemporalKind.DATETIME:
        return email.utils.parsedate_to_datetime(value)
    return dt.datetime.strptime(value, read.format)


def _describe(temporal: TemporalFormat) -> str:
    if temporal.format in _TIMESTAMP_UNITS:
        return f"POSIX timestamps in {_TIMESTAMP_UNITS[temporal.format]}"
    if temporal.format == "iso":
        return f"ISO 8601 {temporal.kind}s"
    if temporal.format == "rfc" and temporal.kind is TemporalKind.DATETIME:
        return "RFC 822 datetimes"
    return f"{temporal.kind}s in format '{temporal.format}'"
