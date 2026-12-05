"""Write fetched pages to ONE Parquet file with a fixed shape, whatever columns the API happened to send."""

import json
from collections.abc import Iterable
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from nyc311.config import COLUMNS

# The fixed shape of every raw file: our 43 columns, the API's update stamp, and 3 lineage columns.
# Everything is a string on purpose: raw keeps values exactly as received; staging converts types later.
LINEAGE = ("_updated_at", "_run_id", "_logical_date", "_extracted_at")
SCHEMA = pa.schema([(name, pa.string()) for name in COLUMNS + LINEAGE])


def to_record(row: dict, run_id: str, logical_date: str, extracted_at: str) -> dict:
    """Turn one API row into a dict with EXACTLY the SCHEMA's columns: no more, no less."""
    record = {}
    for name in COLUMNS:
        record[name] = row.get(name)
    record["_updated_at"] = row.get(":updated_at")
    record["_run_id"] = run_id
    record["_logical_date"] = logical_date
    record["_extracted_at"] = extracted_at
    return record


def write_parquet(
    pages: Iterable[list[dict]],
    path: Path,
    *,
    run_id: str,
    logical_date: str,
    extracted_at: str,
) -> tuple[int, int]:
    """Write all pages into one Parquet file at `path`, page by page. Returns (rows, pages) written.

    Page by page means only one page is in memory at a time, so a 2-million-row baseline is fine.
    No pages at all still produces a valid file with 0 rows: an empty night is recorded, not skipped.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = pages_written = 0
    with pq.ParquetWriter(path, SCHEMA) as parquet_file:
        for page in pages:
            records = [to_record(r, run_id, logical_date, extracted_at) for r in page]
            parquet_file.write_table(pa.Table.from_pylist(records, schema=SCHEMA))
            rows += len(records)
            pages_written += 1
    return rows, pages_written


def write_receipt(path: Path, receipt: dict) -> None:
    """Save the run's receipt (_run.json) as readable JSON.

    Written LAST, after the Parquet file is complete: a receipt means "this run finished".
    """
    # TODO(human): save `receipt` into the file at `path`, as JSON text. Two steps:
    receipt_text = json.dumps(receipt, indent=2)
    path.write_text(receipt_text, encoding="utf-8")

