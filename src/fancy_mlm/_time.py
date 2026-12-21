"""Instants. Every rule compares whole seconds or exact datetimes, never a float timestamp."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fancy_mlm.attribution.errors import InvalidInput

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MIN = datetime.min.replace(tzinfo=UTC)
_MAX = datetime.max.replace(tzinfo=UTC)


def aware(when: datetime, field: str) -> datetime:
    """Refuse a datetime with no time zone: Python reads one as local time, and the twins cannot make one."""
    if when.utcoffset() is None:
        raise InvalidInput(field, f"{field} needs a time zone, for example datetime.now(UTC).")
    return when


def seconds(when: datetime) -> int:
    """Whole seconds since 1970, rounded down, as PHP's getTimestamp()."""
    return (when - _EPOCH) // timedelta(seconds=1)


def from_seconds(value: int) -> datetime:
    """The instant, clamped to what a datetime can hold."""
    try:
        return _EPOCH + timedelta(seconds=value)
    except OverflowError:
        return _MIN if value < 0 else _MAX
