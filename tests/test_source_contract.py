"""Source-contract tests: a fake API publishes the column list we choose. No internet.

This is the design's drill "new upstream column -> contract test flags it": the city won't add a
column for us, so the fake API pretends it did.
"""

import logging

import httpx
import pytest

from nyc311.config import COLUMNS
from nyc311.source_contract import check_source_contract, compare_columns

# What the real metadata lists besides our 43: Socrata system columns and "location" (skipped on purpose).
ALWAYS_THERE = [":id", ":created_at", ":updated_at", "location"]


def fake_metadata(field_names):
    """A client whose 'API' answers every request with this column list, shaped like the real metadata."""

    def answer(request):
        return httpx.Response(200, json={"columns": [{"fieldName": name} for name in field_names]})

    return httpx.Client(transport=httpx.MockTransport(answer))


def test_compare_ignores_system_columns_and_location():
    assert compare_columns(list(COLUMNS) + ALWAYS_THERE) == (set(), set())


def test_same_columns_pass_quietly(caplog):
    with caplog.at_level(logging.INFO, logger="nyc311.source_contract"):
        check_source_contract(fake_metadata(list(COLUMNS) + ALWAYS_THERE))  # must not raise
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert "source contract OK" in caplog.text


def test_new_column_only_warns(caplog):
    with caplog.at_level(logging.WARNING, logger="nyc311.source_contract"):
        check_source_contract(fake_metadata(list(COLUMNS) + ALWAYS_THERE + ["priority"]))  # must not raise
    assert "priority" in caplog.text  # ...but it is flagged


def test_missing_column_fails_the_run():
    without_status = [c for c in COLUMNS if c != "status"] + ALWAYS_THERE
    with pytest.raises(RuntimeError, match="status"):  # passes only if the run is stopped
        check_source_contract(fake_metadata(without_status))
