from datetime import UTC, datetime

from nyc311.soql import keyset_where


def test_window_only():
    lower = datetime(2026, 12, 3, 4, 0, tzinfo=UTC)
    upper = datetime(2026, 12, 4, 4, 0, tzinfo=UTC)
    assert keyset_where(lower, upper) == (
        ":updated_at >= '2026-12-03T04:00:00' AND :updated_at < '2026-12-04T04:00:00'"
    )
