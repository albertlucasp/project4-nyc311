"""Fetch one window's rows from the NYC 311 API, page by page, without skipping or repeating rows."""

from collections.abc import Iterator
from datetime import datetime

import httpx

from nyc311.config import DATASET_URL, PAGE_SIZE
from nyc311.soql import build_query, keyset_where


def fetch_pages(
    client: httpx.Client,
    lower: datetime,
    upper: datetime,
    page_size: int = PAGE_SIZE,
) -> Iterator[list[dict]]:
    """Hand out the window's rows one page at a time.

    Each page continues right after the previous page's last row (the bookmark).
    `yield` works like `return`, except the function keeps going afterwards
    to produce the next page.
    """
    cursor = None  # no bookmark yet: page 1 starts at the beginning of the window

    while True:
        query = build_query(keyset_where(lower, upper, cursor), page_size)
        response = client.get(DATASET_URL, params={"query": query})
        response.raise_for_status()
        rows = response.json()

        if rows:
            yield rows

        if len(rows) < page_size:  # a short (or empty) page means nothing is left
            return
        
        cursor = (rows[-1][":updated_at"], rows[-1]["unique_key"])
