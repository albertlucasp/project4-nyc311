from nyc311.pull_raw import place

DATE, RUN = "extract_date=2026-12-08", "run_id=20261208T231721Z"


def _fake_download(root, receipt=True):
    """What an unpacked artifact looks like: nyc311/extract_date=.../run_id=.../ with data (+ receipt)."""
    run_dir = root / "nyc311" / DATE / RUN
    run_dir.mkdir(parents=True)
    (run_dir / "part-00000.parquet").write_text("rows")
    if receipt:
        (run_dir / "_run.json").write_text('{"rows": 1}')


def test_place_moves_a_new_run(tmp_path):
    downloaded, raw = tmp_path / "download", tmp_path / "raw"
    _fake_download(downloaded)
    assert place(downloaded, raw) == (1, 0)
    assert (raw / DATE / RUN / "_run.json").exists()


def test_place_never_overwrites(tmp_path):
    downloaded, raw = tmp_path / "download", tmp_path / "raw"
    already_here = raw / DATE / RUN
    already_here.mkdir(parents=True)
    (already_here / "_run.json").write_text("ORIGINAL")  # pulled last Saturday

    _fake_download(downloaded)  # the same run, downloaded again this Saturday
    assert place(downloaded, raw) == (0, 1)
    assert (already_here / "_run.json").read_text() == "ORIGINAL"
    assert not (already_here / RUN).exists()  # not nested inside itself either


def test_place_ignores_an_incomplete_run(tmp_path):
    downloaded, raw = tmp_path / "download", tmp_path / "raw"
    _fake_download(downloaded, receipt=False)
    assert place(downloaded, raw) == (0, 0)
