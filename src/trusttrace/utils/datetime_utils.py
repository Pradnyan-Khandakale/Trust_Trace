"""UTC date and timestamp formatting/parsing utilities."""

from __future__ import annotations

from datetime import datetime, timezone


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def format_utc_iso(dt: datetime) -> str:
    """Serialize a timezone-aware datetime as canonical UTC ISO 8601 ending in 'Z'."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Cannot serialize naive datetime without timezone info.")
    utc_dt = dt.astimezone(timezone.utc)
    return utc_dt.isoformat().replace("+00:00", "Z")


def parse_utc_iso(value: str) -> datetime:
    """Parse an ISO 8601 timestamp string and return a UTC-aware datetime."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"Timestamp '{value}' is missing timezone information.")
    return dt.astimezone(timezone.utc)
