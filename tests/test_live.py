"""Live tests: they call the real NYC 311 API. Skipped by `make test`; run with `make test-live`."""

import os
from datetime import UTC, datetime

import httpx
import pytest

from nyc311.config import DATASET_URL
from nyc311.fetch import fetch_pages
from nyc311.soql import keyset_where

pytestmark = pytest.mark.live  # every test in this file is a live test

# A real 1-second window that held 20 rows (several sharing one timestamp) on 2026-12-05.
LOWER = datetime(2026, 12, 4, 2, 46, 16, tzinfo=UTC)
UPPER = datetime(2026, 12, 4, 2, 46, 17, tzinfo=UTC)
PAGE_SIZE = 8


def test_fetch_pages_gets_every_row_exactly_once():
    headers = {"X-App-Token": os.environ["SOCRATA_APP_TOKEN"]}
    with httpx.Client(headers=headers, timeout=300) as client:
        keys = [row["unique_key"] for page in fetch_pages(client, LOWER, UPPER, PAGE_SIZE) for row in page]

        response = client.get(DATASET_URL, params={"query": f"SELECT count(*) AS n WHERE {keyset_where(LOWER, UPPER)}"})
        response.raise_for_status()
        server_count = int(response.json()[0]["n"])

    assert server_count > PAGE_SIZE, "window too small to exercise paging any more: pick a newer window"
    assert len(set(keys)) == len(keys), "fetched duplicate keys"
    assert len(keys) == server_count, "mismatch between fetched and server counts"
