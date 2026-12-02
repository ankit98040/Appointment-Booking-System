"""Input validation and UTC half-open interval helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .exceptions import ValidationError


def validate_identifier(value: object, field_name: str) -> str:
    """Validate that an identifier is a non-empty string after trimming."""
    if not isinstance(value, str):
        raise ValidationError(f"'{field_name}' is required and must be a non-empty string.")
    stripped = value.strip()
    if not stripped:
        raise ValidationError(f"'{field_name}' must not be blank.")
    return stripped


def parse_utc_timestamp(value: object, field_name: str) -> datetime:
    """Parse and validate an explicit UTC timestamp (ISO-8601 string or UTC datetime).

    Naive timestamps, date-only strings, malformed strings, and non-UTC offsets
    are rejected to keep time-zone behavior strictly UTC and unambiguous.
    """
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() != timedelta(0):
            raise ValidationError(
                f"'{field_name}' must be a timezone-aware UTC datetime."
            )
        return value.astimezone(timezone.utc)

    if not isinstance(value, str):
        raise ValidationError(
            f"'{field_name}' must be an ISO-8601 UTC timestamp string (e.g. '2026-12-02T10:00:00Z')."
        )

    raw = value.strip()
    if not raw or ("T" not in raw and "t" not in raw):
        raise ValidationError(
            f"'{field_name}' must be a full ISO-8601 UTC datetime string (e.g. '2026-12-02T10:00:00Z')."
        )

    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError(f"'{field_name}' is not a valid ISO-8601 timestamp: {exc}") from exc

    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise ValidationError(
            f"'{field_name}' must specify UTC ('Z' or '+00:00'). Non-UTC or naive timestamps are rejected."
        )

    return parsed.astimezone(timezone.utc)


def validate_interval(start_time: object, end_time: object) -> tuple[datetime, datetime]:
    """Validate that start_time and end_time are valid UTC timestamps with positive duration."""
    start = parse_utc_timestamp(start_time, "start_time")
    end = parse_utc_timestamp(end_time, "end_time")
    if start >= end:
        raise ValidationError(
            "Appointment duration must be positive ('end_time' must be strictly after 'start_time')."
        )
    return start, end


def intervals_overlap(
    start_a: datetime,
    end_a: datetime,
    start_b: datetime,
    end_b: datetime,
) -> bool:
    """Return True if half-open intervals [start_a, end_a) and [start_b, end_b) overlap.

    Adjacent intervals where one ends at the exact instant the next begins do not overlap.
    """
    return start_a < end_b and start_b < end_a
