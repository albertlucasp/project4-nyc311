"""Warm-up P0: the same real rows saved as JSON and as Parquet. Compare size, then read the Parquet back."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pyarrow as pa
import pyarrow.parquet as pq

from nyc311.fetch import fetch_pages

lower = datetime(2026, 12, 4, 2, 45, 0, tzinfo=UTC)  # a busy 2 minutes of one publish batch
upper = datetime(2026, 12, 4, 2, 47, 0, tzinfo=UTC)

with httpx.Client(headers={"X-App-Token": os.environ["SOCRATA_APP_TOKEN"]}, timeout=300) as client:
    rows = [row for page in fetch_pages(client, lower, upper) for row in page]  # YOUR fetch code
print(f"fetched {len(rows):,} rows")

out = Path("data/demo")  # data/ is gitignored, so nothing here gets committed
out.mkdir(parents=True, exist_ok=True)

(out / "rows.json").write_text(json.dumps(rows))
pq.write_table(pa.Table.from_pylist(rows), out / "rows.parquet")

for name in ("rows.json", "rows.parquet"):
    print(f"{name:<14} {(out / name).stat().st_size / 1e6:6.2f} MB")

table = pq.read_table(out / "rows.parquet")
print(f"\nread back: {table.num_rows:,} rows, {table.num_columns} columns. The first 5 columns and their types:")
for field in list(table.schema)[:5]:
    print(f"   {field.name:<16} {field.type}")

from nyc311.config import COLUMNS  # your 43 columns

missing = [c for c in COLUMNS if c not in table.column_names]
print(f"\ncolumns we asked for but the file does NOT have ({len(missing)}): {missing}")
