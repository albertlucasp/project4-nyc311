"""One-time baseline (the starting snapshot):  python -m nyc311.baseline --since 2025-01-01

Pulls every request that is not Closed, plus Closed requests created since --since (ADR-0001).
The work is split into one chunk per created_date month; each chunk gets its own Parquet + receipt.
A chunk that already has a receipt finished in an earlier run, so a re-run skips it:
a crash after 3 hours picks up where it stopped instead of starting over.
"""

import argparse
import logging
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

from nyc311.config import PAGE_SIZE
from nyc311.extract import RAW_ROOT, _utc_now
from nyc311.fetch import fetch_pages
from nyc311.writer import write_parquet, write_receipt

BASELINE_ROOT = RAW_ROOT / "baseline"
FIRST_MONTH = date(2020, 1, 1)  # the dataset starts here (checked 2026-12-12: 0 rows created before 2020)
BEGINNING = datetime(2000, 1, 1, tzinfo=UTC)  # lower bound for :updated_at, i.e. "since forever"
logger = logging.getLogger(__name__)


def next_month(d: date) -> date:
    """The 1st of the month after d: 2025-03-01 -> 2025-04-01, 2025-12-01 -> 2026-01-01."""
    return date(d.year + 1, 1, 1) if d.month == 12 else date(d.year, d.month + 1, 1)


def month_starts(first: date, last: date) -> list[date]:
    """The 1st of every month from `first` up to and including the month of `last`."""
    months = []
    month = first
    while month <= last:
        months.append(month)
        month = next_month(month)
    return months


def chunk_filter(month: date, since: date) -> str:
    """The `extra` WHERE text for one chunk (one shelf)."""
    return f"created_date >= '{month}' AND created_date < '{next_month(month)}' AND (status != 'Closed' OR created_date >= '{since}')"



def is_done(chunk_dir: Path) -> bool:
    """True if this chunk fully finished in an earlier run (the tick on the checklist)."""
    return (chunk_dir / "_run.json").exists()


def run_baseline(since: date, out_root: Path = BASELINE_ROOT, page_size: int = PAGE_SIZE) -> None:
    token = os.environ.get("SOCRATA_APP_TOKEN")
    if not token:
        raise SystemExit("SOCRATA_APP_TOKEN is not set. Put it in .env and run with: uv run --env-file .env ...")

    today = datetime.now(UTC).date()
    months = month_starts(FIRST_MONTH, today)
    logger.info(f"baseline since {since}: {len(months)} chunks ({months[0]:%Y-%m} to {months[-1]:%Y-%m})")

    with httpx.Client(headers={"X-App-Token": token}, timeout=300) as client:
        for month in months:
            chunk_dir = out_root / f"chunk={month:%Y-%m}"
            if is_done(chunk_dir):
                logger.info(f"chunk {month:%Y-%m}: already done, skipping")
                continue

            started_at = _utc_now()
            run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            # Fixed before the first page. A row NYC rewrites mid-chunk moves past `upper` and drops out
            # of this chunk; the nightly run whose window holds its new :updated_at captures it instead.
            upper = datetime.now(UTC)
            extra = chunk_filter(month, since)

            pages = fetch_pages(client, BEGINNING, upper, page_size, extra)
            rows, page_count = write_parquet(
                pages,
                chunk_dir / "part-00000.parquet",
                run_id=run_id,
                logical_date=str(today),
                extracted_at=started_at,
            )
            receipt = {
                "run_id": run_id,
                "chunk": f"{month:%Y-%m}",
                "since": str(since),
                "filter": extra,
                "window_from": BEGINNING.isoformat(),
                "window_to": upper.isoformat(),
                "rows": rows,
                "pages": page_count,
                "started_at": started_at,
                "finished_at": _utc_now(),
            }
            write_receipt(chunk_dir / "_run.json", receipt)  # the tick: written LAST
            logger.info(f"chunk {month:%Y-%m}: {rows:,} rows in {page_count} pages")

    logger.info("baseline done")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One-time NYC 311 baseline (open + closed since --since).")
    parser.add_argument("--since", required=True, type=date.fromisoformat, help="e.g. 2025-01-01 (ADR-0001)")
    parser.add_argument("--page-size", type=int, default=PAGE_SIZE, help="rows per API request")
    args = parser.parse_args(argv)
    run_baseline(args.since, page_size=args.page_size)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    sys.exit(main())
