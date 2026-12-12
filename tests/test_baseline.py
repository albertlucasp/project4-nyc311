from datetime import date

from nyc311.baseline import chunk_filter, is_done, month_starts


def test_month_starts_covers_every_month():
    months = month_starts(date(2024, 11, 1), date(2025, 2, 14))
    assert months == [date(2024, 11, 1), date(2024, 12, 1), date(2025, 1, 1), date(2025, 2, 1)]


def test_chunk_filter():
    # December 2024 is before `since`, so only its open requests can match (the OR's right side is never true)
    assert chunk_filter(date(2024, 12, 1), since=date(2025, 1, 1)) == (
        "created_date >= '2024-12-01' AND created_date < '2025-01-01'"
        " AND (status != 'Closed' OR created_date >= '2025-01-01')"
    )


def test_is_done_only_after_the_receipt(tmp_path):
    chunk = tmp_path / "chunk=2025-01"
    assert not is_done(chunk)  # never started

    chunk.mkdir()
    (chunk / "part-00000.parquet").write_text("half-written")
    assert not is_done(chunk)  # crashed mid-way: some data, but no receipt

    (chunk / "_run.json").write_text("{}")
    assert is_done(chunk)  # receipt is written last, so the chunk finished
