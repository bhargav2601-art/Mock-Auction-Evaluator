"""
Idempotent production data bootstrap script.
Checks whether the database already contains verified players & matches.
If empty, downloads official Cricsheet ODC-By 1.0 archives, ingests real
ball-by-ball statistics, expands the complete people.csv identity registry,
and computes reproducible player ratings. Zero mock or fabricated data.
"""
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import RAW_DATA_DIR
from app.database import SessionLocal, init_db
from app.models import Match, Player
from app.services.analytics_engine import compute_all_player_analytics
from app.services.cricsheet_ingester import COMPETITION_CATALOG, ingest_cricsheet_corpus

PEOPLE_CSV_URL = "https://cricsheet.org/register/people.csv"


def _download_if_missing(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 1000:
        return
    print(f"Downloading {url} -> {dest.name} ...", flush=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "IPL-Squad-Intelligence/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp, dest.open("wb") as out:
        out.write(resp.read())


def main() -> None:
    init_db()
    db = SessionLocal()
    try:
        m_cnt = db.query(Match).count()
        p_cnt = db.query(Player).count()
        if m_cnt > 100 and p_cnt > 1000:
            print(f"Database already initialized ({m_cnt} matches, {p_cnt} players). Nothing to do.")
            return

        base = RAW_DATA_DIR / "cricsheet"
        for comp in COMPETITION_CATALOG:
            _download_if_missing(comp["source_url"], base / comp["zip_name"])
        _download_if_missing(PEOPLE_CSV_URL, base / "people.csv")

        print("Ingesting verified Cricsheet ball-by-ball datasets...", flush=True)
        ingest_cricsheet_corpus(db, cricsheet_dir=base, min_year=2020, ipl_min_year=2008)
        print("Computing fixed 35/25/20/10/10 player ratings...", flush=True)
        compute_all_player_analytics(db)
    finally:
        db.close()

    # Expand full people.csv identity registry (keeps NULL stats for unlisted players)
    subprocess.run([sys.executable, str(Path(__file__).with_name("expand_people_registry.py"))], check=True)
    print("Production database bootstrap complete.")


if __name__ == "__main__":
    main()
