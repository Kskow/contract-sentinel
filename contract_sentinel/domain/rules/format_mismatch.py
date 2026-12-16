from __future__ import annotations

import datetime as dt
import email.utils
import re
from typing import TYPE_CHECKING

from contract_sentinel.domain.rules.rule import RuleName
from contract_sentinel.domain.rules.violation import Severity, Violation
from contract_sentinel.domain.schema import TemporalKind, Timezone

if TYPE_CHECKING:
    from contract_sentinel.domain.schema import ContractField, TemporalFormat

_TIMESTAMP_UNITS = {"timestamp": "seconds", "timestamp_ms": "milliseconds"}

_AWARENESS = {Timezone.NAIVE: "naive", Timezone.AWARE: "timezone-aware"}

# Day 16 and hour 9 catch day/month swaps and unpadded directives; microseconds and +02:00
# catch fixed patterns.
_NAIVE_SAMPLES = (dt.datetime(2026, 12, 16, 9, 5, 7), dt.datetime(2026, 12, 16, 9, 5, 7, 123456))
_AWARE_SAMPLES = tuple(
    sample.replace(tzinfo=zone)
    for zone in (dt.UTC, dt.timezone(dt.timedelta(hours=2)))
    for sample in _NAIVE_SAMPLES
)

# ISO as both Marshmallow 3 (regex) and 4 (fromisoformat) read it.
_ISO = {
    TemporalKind.DATETIME: (
        re.compile(
            r"\d{4}-\d{1,2}-\d{1,2}[T ]\d{1,2}:\d{1,2}(?::\d{1,2}(?:\.\d{1,12})?)?"
            r"(?:Z|[+-]\d{2}(?::?\d{2})?)?$"
        ),
        dt.datetime.fromisoformat,
    ),
    TemporalKind.DATE: (re.compile(r"\d{4}-\d{1,2}-\d{1,2}$"), dt.date.fromisoformat),
    TemporalKind.TIME: (
        re.compile(r"\d{1,2}:\d{1,2}(?::\d{1,2}(?:\.\d{1,12})?)?"),
        dt.time.fromisoformat,
    ),
}


def check_format_mismatch(
    field_path: str, producer: ContractField, consumer: ContractField
) -> Violation | None:
    """Fails when the consumer cannot parse samples written in the producer's format.

    A producer that leaves the timezone open gets a warning if only one awareness is read.
    """
    if producer.temporal is None or consumer.temporal is None or producer.type != consumer.type:
        return None
    sent, read = producer.temporal, consumer.temporal
    format_fixes = (
        f"Send field '{field_path}' as {_label(read)}.",
        f"Read field '{field_path}' as {_label(sent)}.",
    )

    if sent.format in _TIMESTAMP_UNITS or read.format in _TIMESTAMP_UNITS:
        if sent.format == read.format:
            return None
        return _violation(
            field_path,
            sent,
            read,
            f"Field '{field_path}' is sent as {_label(sent)}, but Consumer reads {_label(read)}.",
            *format_fixes,
        )

    results = [_first_rejection(sent, read, samples) for samples in _sample_groups(sent)]
    rejections = [rejection for rejection in results if rejection is not None]
    if not rejections:
        return None
    value, refused = rejections[0]
    if refused is None:
        reason = f"Consumer reads {_label(read)} and cannot parse '{value}'"
    else:
        reason = f"Consumer rejects {_AWARENESS[refused]} datetimes like '{value}'"

    if len(rejections) < len(results):
        return _violation(
            field_path,
            sent,
            read,
            f"Field '{field_path}' may be sent as naive or timezone-aware datetimes, but {reason}.",
            severity=Severity.WARNING,
        )
    fixes = format_fixes
    if refused is not None and read.timezone is not None:
        offset = "with" if read.timezone is Timezone.AWARE else "without"
        fixes = (
            f"Send {_AWARENESS[read.timezone]} datetimes in field '{field_path}',"
            f" {offset} a UTC offset.",
            f"Accept {_AWARENESS[refused]} datetimes in field '{field_path}'.",
        )
    return _violation(
        field_path,
        sent,
        read,
        f"Field '{field_path}' is sent as {_label(sent)}, but {reason}.",
        *fixes,
    )


def _sample_groups(sent: TemporalFormat) -> tuple[tuple[dt.datetime, ...], ...]:
    """One group per awareness the producer may send."""
    if sent.kind is not TemporalKind.DATETIME or sent.timezone is Timezone.NAIVE:
        return (_NAIVE_SAMPLES,)
    if sent.timezone is Timezone.AWARE:
        return (_AWARE_SAMPLES,)
    return _NAIVE_SAMPLES, _AWARE_SAMPLES


def _first_rejection(
    sent: TemporalFormat, read: TemporalFormat, samples: tuple[dt.datetime, ...]
) -> tuple[str, Timezone | None] | None:
    """The first value the consumer rejects, and the awareness it refused (None: unparsable)."""
    for sample in samples:
        value = _render(sent, sample)
        try:
            parsed = _parse(read, value)
        except (ValueError, TypeError):
            return value, None
        if isinstance(parsed, dt.datetime) and read.timezone is not None:
            awareness = Timezone.AWARE if parsed.utcoffset() is not None else Timezone.NAIVE
            if awareness is not read.timezone:
                return value, awareness
    return None


def _render(sent: TemporalFormat, sample: dt.datetime) -> str:
    value = _as_kind(sample, sent.kind)
    if sent.format == "iso":
        return value.isoformat()
    if sent.format == "rfc" and isinstance(value, dt.datetime):
        return email.utils.format_datetime(value)
    return value.strftime(sent.format)


def _parse(read: TemporalFormat, value: str) -> dt.datetime | dt.date | dt.time:
    if read.format == "iso":
        pattern, parse = _ISO[read.kind]
        if not pattern.match(value):
            raise ValueError(f"{value!r} is not ISO 8601 for every supported parser")
        return parse(value)
    if read.format == "rfc" and read.kind is TemporalKind.DATETIME:
        return email.utils.parsedate_to_datetime(value)
    return _as_kind(dt.datetime.strptime(value, read.format), read.kind)


def _as_kind(value: dt.datetime, kind: TemporalKind) -> dt.datetime | dt.date | dt.time:
    if kind is TemporalKind.DATE:
        return value.date()
    if kind is TemporalKind.TIME:
        return value.time()
    return value


def _label(temporal: TemporalFormat) -> str:
    noun = f"{temporal.kind.value}s"
    if temporal.format in _TIMESTAMP_UNITS:
        return f"POSIX timestamps in {_TIMESTAMP_UNITS[temporal.format]}"
    if temporal.format == "iso":
        return f"ISO 8601 {noun}"
    if temporal.format == "rfc" and temporal.kind is TemporalKind.DATETIME:
        return f"RFC 822 {noun}"
    return f"{noun} in format '{temporal.format}'"


def _violation(
    field_path: str,
    sent: TemporalFormat,
    read: TemporalFormat,
    message: str,
    producer_fix: str = "",
    consumer_fix: str = "",
    *,
    severity: Severity = Severity.CRITICAL,
) -> Violation:
    return Violation(
        rule=RuleName.FORMAT_MISMATCH,
        severity=severity,
        field_path=field_path,
        producer={"temporal": sent.to_dict()},
        consumer={"temporal": read.to_dict()},
        message=message,
        producer_fix=producer_fix,
        consumer_fix=consumer_fix,
    )
