"""
Expands the verified Player database using ALL records from Cricsheet's official ODC-By
people.csv registry (active, retired, domestic, international, U-19, emerging players).
NEVER fabricates statistics: players without ball-by-ball T20 matches in our ingested
corpus keep overall_rating=NULL, data_confidence=0.0, and explicit missing_fields flags.
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import RAW_DATA_DIR
from app.database import SessionLocal
from app.models import Player, PlayerAlias
from app.services.identity_resolver import normalize_name


def main() -> None:
    db = SessionLocal()
    try:
        people_csv = RAW_DATA_DIR / "cricsheet" / "people.csv"
        if not people_csv.exists():
            print("people.csv not found at", people_csv)
            return

        existing_cids = {cid for (cid,) in db.query(Player.cricsheet_id).filter(Player.cricsheet_id.isnot(None)).all()}
        used_uniques = {un for (un,) in db.query(Player.unique_name).all()}

        new_players = []
        skipped_existing = 0
        with people_csv.open("r", encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                cid = (row.get("identifier") or "").strip()
                name = (row.get("name") or "").strip()
                uniq = (row.get("unique_name") or name).strip()
                espn_id = (row.get("key_cricinfo") or "").strip() or None
                if not cid or not name:
                    continue
                if cid in existing_cids:
                    skipped_existing += 1
                    continue
                existing_cids.add(cid)
                if uniq in used_uniques:
                    uniq = f"{uniq} ({cid[:6]})"
                used_uniques.add(uniq)

                new_players.append(Player(
                    cricsheet_id=cid,
                    espn_id=espn_id,
                    official_name=name,
                    unique_name=uniq,
                    nationality=None,
                    is_indian=False,
                    is_overseas=False,
                    is_capped=None,
                    primary_role="Unknown",
                    is_wicketkeeper=False,
                    is_active_recent=False,
                    overall_rating=None,
                    data_confidence=0.0,
                    total_t20_matches=0,
                    total_ipl_matches=0,
                    total_t20i_matches=0,
                    missing_fields=[
                        "t20_ball_by_ball_stats",
                        "date_of_birth",
                        "nationality",
                        "batting_hand",
                        "bowling_style",
                    ],
                    source_references=["cricsheet_people"],
                ))

        for i in range(0, len(new_players), 2000):
            db.bulk_save_objects(new_players[i:i + 2000])
        db.commit()

        total_now = db.query(Player).count()
        print(f"Registry expansion complete: added {len(new_players)} new verified identities (skipped {skipped_existing} existing). Total players in DB: {total_now}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
