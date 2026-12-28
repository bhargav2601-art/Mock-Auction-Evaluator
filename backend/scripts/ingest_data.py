import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal, init_db
from app.models import ResearchJob
from app.services.analytics_engine import compute_all_player_analytics
from app.services.cricsheet_ingester import ingest_cricsheet_corpus


def main() -> None:
    init_db()
    db = SessionLocal()
    job_id = f"ingest-{uuid.uuid4().hex[:8]}"
    job = ResearchJob(id=job_id, job_type="ingest_and_rate", status="running", progress=0.0, message="Starting Cricsheet ingestion")
    db.add(job)
    db.commit()

    def _progress(pct: float, msg: str) -> None:
        print(f"[{pct:5.1f}%] {msg}", flush=True)
        job.progress = pct
        job.message = msg
        db.commit()

    try:
        ing_res = ingest_cricsheet_corpus(db, min_year=2020, ipl_min_year=2008, progress_cb=_progress)
        _progress(96.0, "Computing role-adjusted player analytics and fixed 35/25/20/10/10 ratings")
        ana_res = compute_all_player_analytics(db)
        summary = {**ing_res, "analytics": {k: v for k, v in ana_res.items() if k != "benchmarks"}}
        job.status = "completed"
        job.progress = 100.0
        job.message = f"Ingested {ing_res['matches_ingested']} matches and rated {ana_res['players_rated']} players"
        job.result_summary = summary
        db.commit()
        print("DONE:", summary)
    except Exception as exc:
        job.status = "failed"
        job.error = str(exc)
        db.commit()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
