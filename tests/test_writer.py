"""Writer tests. `tmp_path` is a temporary folder pytest creates for each test and cleans up afterwards."""

import json

import pyarrow.parquet as pq

from nyc311.config import COLUMNS
from nyc311.writer import SCHEMA, write_parquet, write_receipt

# A row shaped like what the API really sends: some columns missing, some unwanted system columns extra.
API_ROW = {
    "unique_key": "71095931",
    "status": "In Progress",
    "created_date": "2026-11-13T02:05:34.000",
    ":updated_at": "2026-11-14T02:38:24.824Z",
    ":id": "row-mrgs-pi83~9r5b",  # extra: must be dropped
    ":@computed_region_f5dn_yrer": "62",  # extra: must be dropped
}
LINEAGE = {"run_id": "20261205T120000Z", "logical_date": "2026-12-05", "extracted_at": "2026-12-05T12:00:03Z"}


def write_and_read(pages, tmp_path):
    path = tmp_path / "part-00000.parquet"
    counts = write_parquet(pages, path, **LINEAGE)
    return counts, pq.read_table(path)


def test_file_always_has_the_fixed_shape(tmp_path):
    _, table = write_and_read([[API_ROW]], tmp_path)
    assert table.schema.equals(SCHEMA)  # exactly our 47 columns, in order, all strings
    assert len(table.column_names) == len(COLUMNS) + 4


def test_missing_column_becomes_null_and_extras_are_dropped(tmp_path):
    _, table = write_and_read([[API_ROW]], tmp_path)
    row = table.to_pylist()[0]
    assert row["descriptor_2"] is None  # the API didn't send it -> empty, not missing
    assert ":id" not in row  # the API sent it, we didn't ask -> dropped


def test_updated_at_and_lineage_are_filled(tmp_path):
    _, table = write_and_read([[API_ROW]], tmp_path)
    row = table.to_pylist()[0]
    assert row["_updated_at"] == "2026-11-14T02:38:24.824Z"
    assert row["_run_id"] == "20261205T120000Z"
    assert row["_logical_date"] == "2026-12-05"


def test_rows_and_pages_are_counted(tmp_path):
    (rows, pages), table = write_and_read([[API_ROW, API_ROW], [API_ROW]], tmp_path)
    assert (rows, pages) == (3, 2)
    assert table.num_rows == 3


def test_empty_night_still_writes_a_file(tmp_path):
    (rows, pages), table = write_and_read([], tmp_path)  # no pages at all
    assert (rows, pages) == (0, 0)
    assert table.num_rows == 0
    assert table.schema.equals(SCHEMA)  # same shape, just no rows


def test_receipt_is_saved_and_reads_back_the_same(tmp_path):
    receipt = {"run_id": "20261205T120004Z", "logical_date": "2026-12-05", "rows": 3, "pages": 2}
    path = tmp_path / "_run.json"
    write_receipt(path, receipt)
    assert json.loads(path.read_text()) == receipt  # read the file back: same content
