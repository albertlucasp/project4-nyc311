"""Capture one night of NYC 311 data:  python -m nyc311.extract --logical-date 2026-12-05

Runs every piece in order: window -> fetch (paging + retries) -> Parquet -> receipt (LAST).
"""

import argparse
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

from nyc311.config import PAGE_SIZE, OVERLAP
from nyc311.fetch import fetch_pages
from nyc311.source_contract import check_source_contract
from nyc311.window import capture_window
from nyc311.writer import write_parquet, write_receipt
import logging

RAW_ROOT = Path("data/raw/nyc311")
logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_extract(logical_date: date, out_root: Path = RAW_ROOT, page_size: int = PAGE_SIZE) -> dict:
    """Capture one logical date's window into one Parquet file plus its receipt. Returns the receipt."""
    token = os.environ.get("SOCRATA_APP_TOKEN")
    if not token:  # fail early and clearly, not with a confusing 403 later
        raise SystemExit("SOCRATA_APP_TOKEN is not set. Put it in .env and run with: uv run --env-file .env ...")

    started_at = _utc_now()
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")  # e.g. 20261205T120004Z
    folder = out_root / f"extract_date={logical_date}" / f"run_id={run_id}"

    lower, upper = capture_window(logical_date, overlap=OVERLAP)
    logger.info(f"capture {logical_date}: window{lower:%Y-%m-%dT%H:%M} to {upper:%Y-%m-%dT%H:%M}")

    with httpx.Client(headers={"X-App-Token": token}, timeout=300) as client:
        check_source_contract(client)  # stops the run BEFORE anything is written if our columns changed upstream
        pages = fetch_pages(client, lower, upper, page_size)
        rows, page_count = write_parquet(
            pages,
            folder / "part-00000.parquet",
            run_id=run_id,
            logical_date=str(logical_date),
            extracted_at=started_at,
        )

    receipt = {
        "run_id": run_id,
        "logical_date": str(logical_date),
        "window_from": lower.isoformat(),       
        "window_to": upper.isoformat(),
        "rows": rows,         
        "pages": page_count,
        "started_at": started_at,
        "finished_at": _utc_now()
    }

    write_receipt(folder / "_run.json", receipt)
    logger.info(f"done: {rows:,} rows in {page_count} pages -> {folder}")
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capture one night of NYC 311 data.")
    parser.add_argument("--logical-date", required=True, type=date.fromisoformat, help="e.g. 2026-12-05")
    parser.add_argument("--page-size", type=int, default=PAGE_SIZE, help="rows per API request")
    args = parser.parse_args(argv)

    receipt = run_extract(args.logical_date, page_size=args.page_size)
    print(f"captured {receipt['rows']:,} rows in {receipt['pages']} pages ({receipt['logical_date']})")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    sys.exit(main())
