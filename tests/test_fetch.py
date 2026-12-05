"""Retry tests: a fake server answers with the status codes we choose. No internet, no waiting."""

import httpx
import pytest

from nyc311.fetch import _get_page

def fast_get_page(client, query):
    """The same _get_page, but with a 'sleep' that doesn't wait, so tests don't sleep 2s, 4s, 8s..."""
    return _get_page(client, query, sleep=lambda seconds: None)


def fake_server(status_codes):
    """Build a client whose 'server' answers with the given status codes, one per request.

    Returns (client, calls). `calls` is a list that grows by one item per request,
    so len(calls) tells you how many times we asked.
    """
    calls = []

    def answer(request):
        status = status_codes[len(calls)]
        calls.append(status)
        return httpx.Response(status, json=[{"unique_key": "1"}] if status == 200 else {"error": "x"})

    return httpx.Client(transport=httpx.MockTransport(answer), base_url="https://fake"), calls


def test_retries_then_succeeds():
    client, calls = fake_server([503, 503, 200])  # busy, busy, then OK
    rows = fast_get_page(client, "any query")
    assert rows == [{"unique_key": "1"}]  # we got the rows the server finally sent
    assert len(calls) == 3  # busy, busy, OK: three requests in total


def test_gives_up_after_6_tries():
    client, calls = fake_server([503] * 10)  # always busy
    with pytest.raises(httpx.HTTPStatusError):  # the test passes only if this error IS raised
        fast_get_page(client, "any query")
    assert len(calls) == 6  # tried 6 times, then gave up loudly (not 7, not forever)


def test_does_not_retry_a_bad_token():
    client, calls = fake_server([403, 200])  # 403 = bad token: retrying can't fix it
    with pytest.raises(httpx.HTTPStatusError):
        fast_get_page(client, "any query")
    assert len(calls) == 1  # a bad token is permanent: no second try
