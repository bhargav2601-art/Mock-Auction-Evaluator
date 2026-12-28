import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import PROCESSED_DATA_DIR
from app.database import SessionLocal
from app.services.simulator import backtest_match_models


def main() -> None:
    db = SessionLocal()
    try:
        res = backtest_match_models(db, competition_code="IPL")
        out_path = PROCESSED_DATA_DIR / "backtest_report.json"
        out_path.write_text(json.dumps(res, indent=2))
        print(json.dumps(res, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
