from datetime import UTC, date, datetime, timedelta

from nyc311.window import capture_window


def test_window_for_nov_22():
    start, end = capture_window(date(2026, 11, 22), overlap=timedelta(0))
    assert start == datetime(2026, 11, 21, 4, 0, tzinfo=UTC)
    assert end == datetime(2026, 11, 22, 4, 0, tzinfo=UTC)