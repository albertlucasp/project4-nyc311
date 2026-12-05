"""Fetch one window's rows from the NYC 311 API, page by page, without skipping or repeating rows."""

from collections.abc import Iterator
from datetime import datetime

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from nyc311.config import DATASET_URL, PAGE_SIZE
from nyc311.soql import build_query, keyset_where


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



@retry(
    retry=retry_if_exception(_is_temporary),       # only retry errors YOU call temporary
    stop=stop_after_attempt(6),                     # at most 6 tries in total
    wait=wait_exponential(multiplier=2, max=60),    # wait 2s, 4s, 8s, ... up to 60s between tries
    reraise=True,                                   # after the last try, raise the real error (fail loudly)
)
def _get_page(client: httpx.Client, query: str) -> list[dict]:
    """Send one page's question to the API and return its rows, retrying temporary failures."""
    response = client.get(DATASET_URL, params={"query": query})
    response.raise_for_status()
    return response.json()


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
        rows = _get_page(client, query)  # one request, with retries

        if rows:
            yield rows

        if len(rows) < page_size:  # a short (or empty) page means nothing is left
            return
        
        cursor = (rows[-1][":updated_at"], rows[-1]["unique_key"])
