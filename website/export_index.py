"""Publish the master CSV and browser index from completed lecture shards."""
import fcntl
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "library"))
from store import DATA, LEDGER_FILE, MISSING_INDEX, LocalIndexUnavailable, ledger, publish

if __name__=="__main__":
    if not LEDGER_FILE.is_file():
        sys.exit(MISSING_INDEX)
    with (DATA/".ingest.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with closing(ledger()) as db:
                publish(db)
        except LocalIndexUnavailable as exc:
            sys.exit(str(exc))
