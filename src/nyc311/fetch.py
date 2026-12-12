"""Fetch one window's rows from the NYC 311 API, page by page, without skipping or repeating rows."""

from collections.abc import Iterator
from datetime import datetime

import time

import httpx

from nyc311.config import DATASET_URL, PAGE_SIZE
from nyc311.soql import build_query, keyset_where
import logging

logger = logging.getLogger(__name__)
# HTTP status codes that mean "busy or broken right now, try again later"
TEMPORARY_STATUS = {429, 500, 502, 503, 504}

def _is_temporary(error: BaseException) -> bool:
    """True if this error is worth retrying: the same request may work a little later."""
    if isinstance(error, httpx.TimeoutException):
        return True
    if isinstance(error, httpx.TransportError):
        return True
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code in TEMPORARY_STATUS
    else:
        return False



MAX_ATTEMPTS = 6  # one first try + up to 5 retries


def _get_page(client: httpx.Client, query: str, sleep=time.sleep) -> list[dict]:
    """Send one page's question to the API and return its rows.

    Temporary failures are retried (up to MAX_ATTEMPTS tries in total, waiting 2s, 4s, 8s, ...
    between them). Anything else, or a failure on the last try, is raised: the job fails loudly.
    `sleep` is a parameter only so tests can pass in a sleep that doesn't actually wait.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):  # attempt = 1, 2, ..., 6
        try:
            response = client.get(DATASET_URL, params={"query": query})
            response.raise_for_status()
            return response.json()  # success: leave the function with the rows
        except httpx.HTTPError as error:
            if not _is_temporary(error) or attempt == MAX_ATTEMPTS:
                raise
            else:
                wait = min(2 ** attempt,60)
                logger.warning(f"attempt {attempt} failed with {error!r}, waiting {wait}s before retrying")
                sleep(wait)  # wait 2s, 4s, 8s, 16s, 32s, 60s (max) before retrying


def fetch_pages(
    client: httpx.Client,
    lower: datetime,
    upper: datetime,
    page_size: int = PAGE_SIZE,
    extra: str | None = None,
) -> Iterator[list[dict]]:
    """Hand out the window's rows one page at a time.

    Each page continues right after the previous page's last row (the bookmark).
    `yield` works like `return`, except the function keeps going afterwards
    to produce the next page.
    """
    cursor = None  # no bookmark yet: page 1 starts at the beginning of the window
    page_number = 0
    total = 0

    while True:
        query = build_query(keyset_where(lower, upper, cursor, extra), page_size)
        rows = _get_page(client, query)  # one request, with retries
        page_number += 1
        total += len(rows)
        logger.info(f"page {page_number}: {len(rows):,} rows (total {total:,} so far)")

        if rows:
            yield rows

        if len(rows) < page_size:  # a short (or empty) page means nothing is left
            return
        
        cursor = (rows[-1][":updated_at"], rows[-1]["unique_key"])
