from datetime import UTC, datetime

from nyc311.soql import build_query, keyset_where


def test_window_only():
    lower = datetime(2026, 12, 3, 4, 0, tzinfo=UTC)
    upper = datetime(2026, 12, 4, 4, 0, tzinfo=UTC)
    assert keyset_where(lower, upper) == (
        ":updated_at >= '2026-12-03T04:00:00' AND :updated_at < '2026-12-04T04:00:00'"
    )


def test_after_cursor():
    lower = datetime(2026, 12, 3, 4, 0, tzinfo=UTC)
    upper = datetime(2026, 12, 4, 4, 0, tzinfo=UTC)
    cursor = ("2026-12-04T02:33:04.000Z", "45307771")  # last row of page 1 in your W1 demo
    assert keyset_where(lower, upper, cursor) == (
        ":updated_at >= '2026-12-03T04:00:00' AND :updated_at < '2026-12-04T04:00:00'"
        " AND (:updated_at > '2026-12-04T02:33:04.000Z'"
        " OR (:updated_at = '2026-12-04T02:33:04.000Z' AND unique_key > '45307771'))"
    )


def test_build_query():
    q = build_query("X", page_size=5)  # "X" stands in for any WHERE text
    assert q.startswith("SELECT unique_key, created_date, closed_date, ")
    assert ", latitude, longitude, :updated_at WHERE X ORDER BY" in q
    assert q.endswith("ORDER BY :updated_at, unique_key LIMIT 5")


def test_extra_filter_is_wrapped_in_brackets():
    lower = datetime(2026, 12, 3, 4, 0, tzinfo=UTC)
    upper = datetime(2026, 12, 4, 4, 0, tzinfo=UTC)
    where = keyset_where(lower, upper, extra="status != 'Closed' OR created_date >= '2025-01-01'")
    assert where.endswith(" AND (status != 'Closed' OR created_date >= '2025-01-01')")
