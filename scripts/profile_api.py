"""Profile the NYC 311 dataset through the Socrata v3 API (Saturday 1, Task 1).

Every query is a server-side SoQL aggregate, so nothing big is downloaded.
Each section prints the numbers for one question in docs/profiling.md.

Needs:  export SOCRATA_APP_TOKEN='...'      (v3 refuses requests without a token)
Run:    uv run --with httpx python scripts/profile_api.py | tee docs/profiling-output.txt

Written by Claude on 2026-11-14 because Albert had to leave. Next session:
Albert reads it top to bottom and explains each function back before Task 2.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import httpx

URL = "https://data.cityofnewyork.us/api/v3/views/erm2-nwe9/query.json"
NOW = datetime.now(UTC)


def soql(client: httpx.Client, query: str) -> list[dict]:
    """Send one SoQL query to the v3 endpoint and return the rows (a list of dicts)."""
    response = client.get(URL, params={"query": query})
    response.raise_for_status()  # fail loudly on 403/500 instead of printing an error page
    return response.json()


def ts(dt: datetime) -> str:
    """SoQL compares against timestamps written without a timezone suffix."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def section(title: str) -> None:
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}")


def q1_q2_publish_batches(c: httpx.Client) -> None:
    """How often does Socrata (re)write rows, and in what batch sizes and at what times?"""
    section("1+2. Publish batches by :updated_at, last 14 days  -> answers (a) and (b)")
    rows = soql(
        c,
        f"SELECT :updated_at, count(*) AS n "
        f"WHERE :updated_at > '{ts(NOW - timedelta(days=14))}' "
        f"GROUP BY :updated_at ORDER BY :updated_at LIMIT 50000",
    )
    by_day: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for r in rows:
        u = r[":updated_at"]
        by_day[u[:10]].append((u[11:19], int(r["n"])))
    print(f"{'day (UTC)':<12}{'batches':>8}{'rows':>10}{'biggest batch':>16}  latest batch time (UTC)")
    for day, batches in sorted(by_day.items()):
        total = sum(n for _, n in batches)
        biggest = max(n for _, n in batches)
        latest = max(t for t, _ in batches)
        print(f"{day:<12}{len(batches):>8}{total:>10,}{biggest:>16,}  {latest}")
    print("\nAll batches with more than 1,000 rows:")
    for day, batches in sorted(by_day.items()):
        for t, n in batches:
            if n > 1000:
                print(f"  {day} {t}  {n:>9,}")


def q3_status(c: httpx.Client) -> None:
    """What statuses exist, and how old are the requests that are still open?"""
    section("3. Status distribution, and non-closed requests by created year  -> (e)")
    for r in soql(c, "SELECT status, count(*) AS n GROUP BY status ORDER BY count(*) DESC"):
        print(f"  {r.get('status', '<null>'):<14}{int(r['n']):>12,}")
    print("\n  non-closed requests by created year:")
    for r in soql(
        c,
        "SELECT date_extract_y(created_date) AS y, count(*) AS n "
        "WHERE status != 'Closed' GROUP BY date_extract_y(created_date) "
        "ORDER BY date_extract_y(created_date)",
    ):
        print(f"    {r.get('y', '<null>'):<6}{int(r['n']):>10,}")


def q4_date_sanity(c: httpx.Client) -> None:
    """Which date combinations make no sense? Staging will have to handle these."""
    section("4. Date sanity  -> (d)")
    checks = {
        "closed_date < created_date": "closed_date < created_date",
        "created_date in the future": f"created_date > '{ts(NOW)}'",
        "status Closed but closed_date null": "status = 'Closed' AND closed_date IS NULL",
        "closed_date set but status not Closed": "status != 'Closed' AND closed_date IS NOT NULL",
    }
    for label, where in checks.items():
        n = int(soql(c, f"SELECT count(*) AS n WHERE {where}")[0]["n"])
        print(f"  {label:<42}{n:>12,}")


def q5_key_shape(c: httpx.Client) -> None:
    """Is unique_key really unique, and how long is it? (Matters for the keyset TODO.)"""
    section("5. unique_key shape  -> keyset predicate (Task 3)")
    r = soql(
        c,
        "SELECT min(length(unique_key)) AS mn, max(length(unique_key)) AS mx, "
        "count(*) AS n, count(distinct unique_key) AS d",
    )[0]
    n, d = int(r["n"]), int(r["d"])          # numbers come back as text, so convert
    print(f"  length min={r['mn']}  max={r['mx']}")
    print(f"  rows={n:,}  distinct keys={d:,}")
    print("  unique ✅" if n == d else f"  NOT unique: {n - d:,} extra rows")

def q6_nightly_size(c: httpx.Client) -> None:
    """How big is one night's capture window? This sizes the GitHub Actions artifact."""
    section("6. Size of the last full capture window  -> (c)")
    upper = NOW.replace(hour=4, minute=0, second=0, microsecond=0)
    if NOW < upper:
        upper -= timedelta(days=1)
    lower = upper - timedelta(days=1)
    n = int(
        soql(c, f"SELECT count(*) AS n WHERE :updated_at >= '{ts(lower)}' AND :updated_at < '{ts(upper)}'")[0]["n"]
    )
    sample = soql(c, "SELECT * LIMIT 1000")
    bytes_per_row = len(json.dumps(sample)) / max(len(sample), 1)
    print(f"  window [{ts(lower)}Z, {ts(upper)}Z): {n:,} rows")
    print(f"  ~{bytes_per_row:,.0f} bytes/row as JSON -> ~{n * bytes_per_row / 1e6:,.1f} MB JSON for that night")
    print("  (Parquet will be much smaller; Task 4 measures the real size.)")


def main() -> None:
    token = os.environ.get("SOCRATA_APP_TOKEN")
    if not token:
        raise SystemExit("SOCRATA_APP_TOKEN is not set. Run: export SOCRATA_APP_TOKEN='...'")
    with httpx.Client(headers={"X-App-Token": token}, timeout=120) as c:
        for q in (q1_q2_publish_batches, q3_status, q4_date_sanity, q5_key_shape, q6_nightly_size):
            try:
                q(c)
            except httpx.HTTPError as e:
                # One failing section shouldn't hide the others' answers.
                print(f"  !! {q.__name__} failed: {e}")
    print(f"\nprofiled at {ts(NOW)}Z")


if __name__ == "__main__":
    main()
