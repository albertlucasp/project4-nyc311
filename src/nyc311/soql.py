"""Build the SoQL text we send to the NYC 311 API."""

from datetime import datetime


def _ts(dt: datetime) -> str:
    """Write a datetime the way SoQL expects it: 2026-12-03T04:00:00 (no microseconds, no timezone)."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def keyset_where(lower: datetime, upper: datetime) -> str:
    """The WHERE text that selects rows whose :updated_at is in the window [lower, upper)."""
    lo = _ts(lower)  # e.g. '2026-12-03T04:00:00'
    hi = _ts(upper)  # e.g. '2026-12-04T04:00:00'

    return f":updated_at >= '{lo}' AND :updated_at < '{hi}'"
