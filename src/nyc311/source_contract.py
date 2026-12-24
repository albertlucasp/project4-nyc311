"""Check source schemas that will return WARN or FAIL"""

import logging

import httpx

from nyc311.config import COLUMNS, METADATA_URL

logger = logging.getLogger(__name__)


def compare_columns(
    api_cols: list[str], expected_cols: tuple[str, ...] = COLUMNS
) -> tuple[set[str], set[str]]:
    """Return (new, missing): columns the city has that we don't ask for, and columns we ask for that the city no longer has."""
    source_cols = {
        col for col in api_cols if not col.startswith(":") and col != "location"
    }
    dest_cols = set(expected_cols)

    new_cols = source_cols - dest_cols
    missing_cols = dest_cols - source_cols

    return (new_cols, missing_cols)


def check_source_contract(client: httpx.Client) -> None:
    """
    Fail if a column we capture is missing upstream (API); warn if the city added one.
    """
    response = client.get(METADATA_URL)
    response.raise_for_status()
    data = response.json()
    api_cols = [c["fieldName"] for c in data["columns"]]
    new_cols, missing_cols = compare_columns(api_cols, COLUMNS)

    if missing_cols:  # FAIL: we cannot capture correctly without these
        raise RuntimeError(
            f"source contract broken: source no longer has {sorted(missing_cols)}. "
            "Update COLUMNS in config.py before capturing again."
        )
    if (
        new_cols
    ):  # WARN: what we capture is still correct; decide later whether to add them
        logger.warning(
            f"source contract: source added {sorted(new_cols)}. "
            "They are not captured; add them to COLUMNS in config.py if we want them."
        )
    else:
        logger.info(
            f"source contract OK: all {len(COLUMNS)} columns present, nothing new"
        )
