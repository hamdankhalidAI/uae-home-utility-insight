"""Strict parsing of numbers and timestamps from untrusted input."""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from utility_insight.core.errors import InsightError


def parse_number(value: Any, name: str) -> Decimal:
    """Return a finite, non-negative Decimal. Thousands separators are allowed."""
    try:
        result = Decimal(str(value).replace(",", "").strip())
        if not result.is_finite() or result < 0:
            raise ValueError
    except (InvalidOperation, ValueError) as exc:
        raise InsightError(f"{name} must be a finite non-negative number.") from exc
    return result


def parse_hour(value: Any) -> datetime:
    """Parse an ISO 8601 timestamp that has an offset and starts on the hour."""
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if moment.utcoffset() is None or moment.minute or moment.second or moment.microsecond:
            raise ValueError
    except (ValueError, TypeError, AttributeError) as exc:
        raise InsightError(
            "Timestamps must be ISO 8601 with a UTC offset, aligned to the hour."
        ) from exc
    return moment


def utc(moment: datetime) -> datetime:
    """Convert to UTC, so that hours compare correctly across offsets."""
    return moment.astimezone(UTC)
