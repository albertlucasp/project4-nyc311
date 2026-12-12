"""Build the SoQL text we send to the NYC 311 API."""

from datetime import datetime

from nyc311.config import COLUMNS


def _ts(dt: datetime) -> str:
    """Write a datetime the way SoQL expects it: 2026-12-03T04:00:00 (no microseconds, no timezone)."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def keyset_where(
    lower: datetime,
    upper: datetime,
    cursor: tuple[str, str] | None = None,
    extra: str | None = None
) -> str:
    """The WHERE text for rows in the window [lower, upper), optionally only those AFTER `cursor`.

    `cursor` is the last row we already have: (its :updated_at, its unique_key),
    exactly as the API returned them, e.g. ("2026-12-04T02:33:04.000Z", "45307771").
    """
    lo = _ts(lower)  # e.g. '2026-12-03T04:00:00'
    hi = _ts(upper)  # e.g. '2026-12-04T04:00:00'
    window = f":updated_at >= '{lo}' AND :updated_at < '{hi}'"

    if cursor is None:  # first page: nothing seen yet, so just the window
        where = window
    else:
        last_time, last_key = cursor
        where = f"{window} AND (:updated_at > '{last_time}' OR (:updated_at = '{last_time}' AND unique_key > '{last_key}'))"

    if extra is not None:  # baseline only: narrow every page (page 1 included) with the extra filter
        where += f" AND ({extra})"

    return where

def build_query(where: str, page_size: int) -> str:
    """The full SoQL question for ONE page: which columns, which rows (`where`), what order, how many."""
    
    columns = ", ".join(COLUMNS)

    return f"SELECT {columns}, :updated_at WHERE {where} ORDER BY :updated_at, unique_key LIMIT {page_size}"
