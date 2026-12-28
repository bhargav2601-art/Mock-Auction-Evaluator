"""Idempotently decompress backend/seed/ipl_intelligence.db.gz into the runtime SQLite path."""
import gzip
import os
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import PROCESSED_DATA_DIR, get_settings


def main() -> None:
    settings = get_settings()
    url = settings.normalized_database_url
    if not url.startswith("sqlite"):
        print("Non-SQLite DATABASE_URL configured; skipping SQLite seed unpack.")
        return

    # Derive exact target file path from SQLAlchemy URL (e.g., sqlite:////app/data/processed/ipl_intelligence.db)
    raw_path = url[len("sqlite:///"):]
    target = Path(raw_path) if raw_path else (PROCESSED_DATA_DIR / "ipl_intelligence.db")
    if target.exists() and target.stat().st_size > 1_000_000:
        print(f"Runtime SQLite DB already exists at {target} ({target.stat().st_size} bytes).")
        return

    seed = Path(__file__).resolve().parents[1] / "seed" / "ipl_intelligence.db.gz"
    if not seed.exists():
        print(f"ERROR: Seed archive not found at {seed}", file=sys.stderr)
        sys.exit(1)

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_target = target.with_suffix(".db.tmp")
    with gzip.open(seed, "rb") as fin, tmp_target.open("wb") as fout:
        shutil.copyfileobj(fin, fout)
    os.replace(tmp_target, target)

    con = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
    ic = con.execute("PRAGMA integrity_check").fetchall()
    players = con.execute("SELECT COUNT(*) FROM players").fetchone()[0]
    matches = con.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
    con.close()
    if ic != [("ok",)]:
        raise RuntimeError(f"Unpacked SQLite integrity check failed: {ic}")
    print(f"Unpacked seed DB -> {target} ({target.stat().st_size} bytes, players={players}, matches={matches})")


if __name__ == "__main__":
    main()
