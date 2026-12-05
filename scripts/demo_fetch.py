"""Watch fetch_pages run: one real 1-second window (20 rows), asked for 8 rows per page."""

import os
from datetime import UTC, datetime

import httpx

from nyc311.fetch import fetch_pages

lower = datetime(2026, 12, 4, 2, 46, 16, tzinfo=UTC)
upper = datetime(2026, 12, 4, 2, 46, 17, tzinfo=UTC)

with httpx.Client(headers={"X-App-Token": os.environ["SOCRATA_APP_TOKEN"]}, timeout=300) as client:
    total = 0
    for number, page in enumerate(fetch_pages(client, lower, upper, page_size=8), start=1):
        last = page[-1]
        total += len(page)
        print(
            f"page {number}: {len(page)} rows | first key {page[0]['unique_key']} "
            f"| last key {last['unique_key']} at {last[':updated_at'][11:23]}"
        )
    print(f"total: {total} rows (the server says this window holds 20)")
