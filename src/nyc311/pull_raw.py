"""Bring the nightly captures home from GitHub:  python -m nyc311.pull_raw

GitHub keeps each capture artifact for 14 days only. This downloads every artifact that hasn't
expired and moves its run folders into data/raw/nyc311/, next to the baseline.
Raw is written once: a run folder that is already on the laptop is never overwritten.
Needs the GitHub CLI, logged in (`gh auth login`).
"""

import json
import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from nyc311.extract import RAW_ROOT

REPO = "albertlucasp/project4-nyc311"
logger = logging.getLogger(__name__)


def _gh(*args: str) -> str:
    """Run one `gh` command and return what it prints. check=True: if gh fails, we fail loudly."""
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def list_artifacts() -> list[dict]:
    """Every capture artifact still on GitHub, e.g. {"id": 166..., "name": "raw-nyc311-2026-12-10", "run": 489...}."""
    out = _gh(
        "api", "--paginate", f"repos/{REPO}/actions/artifacts",
        "--jq", '.artifacts[] | select(.expired | not) | {id, name, run: .workflow_run.id}',
    )
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def download(artifact: dict, destination: Path) -> None:
    """Unpack one artifact into `destination` (gh refuses to write over existing files, so `destination` must be fresh)."""
    _gh("run", "download", str(artifact["run"]), "-R", REPO, "-n", artifact["name"], "-D", str(destination))


def place(downloaded: Path, raw_root: Path = RAW_ROOT) -> tuple[int, int]:
    """Move every complete run folder found under `downloaded` into `raw_root`. Returns (moved, skipped)."""
    moved = skipped = 0
    for receipt in sorted(downloaded.rglob("_run.json")):  # only complete runs have a receipt
        run_dir = receipt.parent  # .../extract_date=2026-12-10/run_id=20261212T063359Z
        dest = raw_root / run_dir.parent.name / run_dir.name  # data/raw/nyc311/extract_date=.../run_id=...

        # TODO(human): the write-once guard (2-3 lines). If `dest` already exists: count it as skipped,
        #   log it, and go on to the next receipt WITHOUT touching anything.
        # Check: tests/test_pull_raw.py::test_place_never_overwrites
        if dest.exists():
            skipped += 1
            logger.info(f"skipped {dest.parent.name}/{dest.name} (already on disk)")
            continue

        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(run_dir, dest)
        moved += 1
        logger.info(f"pulled {dest.parent.name}/{dest.name}")
    return moved, skipped


def main() -> int:
    artifacts = list_artifacts()
    logger.info(f"{len(artifacts)} artifacts on GitHub")
    moved = skipped = 0
    with tempfile.TemporaryDirectory() as tmp:  # deleted automatically at the end
        for artifact in artifacts:
            into = Path(tmp) / str(artifact["id"])
            download(artifact, into)
            m, s = place(into)
            moved, skipped = moved + m, skipped + s
    logger.info(f"done: {moved} new run folders, {skipped} already on disk")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s", datefmt="%H:%M:%S")
    sys.exit(main())
