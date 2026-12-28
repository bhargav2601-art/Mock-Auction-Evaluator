import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import PROCESSED_DATA_DIR, get_settings
from app.database import SessionLocal, get_db
from app.models import (
    Competition,
    DataConflict,
    DataSource,
    Match,
    Player,
    ResearchJob,
    Venue,
)
from app.services.ai_explainer import answer_analyst_query
from app.services.analytics_engine import FIXED_WEIGHTS, WINDOW_OVERLAP_NOTES
from app.services.simulator import backtest_match_models
from app.services.team_scoring_engine import TEAM_CATEGORIES, TIE_BREAKER_ORDER

router = APIRouter(tags=["Research, Transparency & AI"])


class AiQueryReq(BaseModel):
    query: str
    session_id: Optional[int] = None


@router.get("/api/research/sources")
def list_sources(db: Session = Depends(get_db)):
    sources = db.query(DataSource).order_by(DataSource.matches_ingested.desc()).all()
    comps = db.query(Competition).all()
    return {
        "sources": [
            {
                "code": s.code,
                "name": s.name,
                "source_url": s.source_url,
                "competition": s.competition,
                "season_range": s.season_range,
                "format_type": s.format_type,
                "retrieved_at": s.retrieved_at.isoformat() if s.retrieved_at else None,
                "statistical_cutoff_date": str(s.statistical_cutoff_date) if s.statistical_cutoff_date else None,
                "reliability_score": s.reliability_score,
                "license": s.license,
                "verification_status": s.verification_status,
                "matches_ingested": s.matches_ingested,
                "missing_data_notes": s.missing_data_notes,
                "checksum_sha256": s.checksum_sha256,
            }
            for s in sources
        ],
        "competitions": [
            {
                "code": c.code,
                "name": c.name,
                "format_type": c.format_type,
                "region": c.region,
                "strength_multiplier": c.strength_multiplier,
                "is_non_standard_format": c.is_non_standard_format,
            }
            for c in comps
        ],
    }


@router.get("/api/research/coverage")
def data_coverage(db: Session = Depends(get_db)):
    total_p = db.query(func.count(Player.id)).scalar() or 0
    with_ipl = db.query(func.count(Player.id)).filter(Player.total_ipl_matches > 0).scalar() or 0
    with_t20i = db.query(func.count(Player.id)).filter(Player.total_t20i_matches > 0).scalar() or 0
    indian = db.query(func.count(Player.id)).filter(Player.is_indian.is_(True)).scalar() or 0
    uncapped = db.query(func.count(Player.id)).filter(Player.is_capped.is_(False)).scalar() or 0
    unknown_nat = db.query(func.count(Player.id)).filter(Player.nationality.is_(None)).scalar() or 0
    total_m = db.query(func.count(Match.id)).scalar() or 0
    total_v = db.query(func.count(Venue.id)).scalar() or 0
    open_conflicts = db.query(func.count(DataConflict.id)).filter(DataConflict.status == "open").scalar() or 0

    return {
        "players_total": total_p,
        "with_ipl_history": with_ipl,
        "with_t20i_history": with_t20i,
        "indian_players": indian,
        "uncapped_players": uncapped,
        "missing_nationality_count": unknown_nat,
        "matches_total": total_m,
        "venues_total": total_v,
        "open_conflicts": open_conflicts,
    }


@router.get("/api/research/conflicts")
def list_conflicts(limit: int = 50, db: Session = Depends(get_db)):
    rows = db.query(DataConflict).order_by(DataConflict.id.asc()).limit(limit).all()
    return {
        "items": [
            {
                "id": c.id,
                "entity_type": c.entity_type,
                "entity_ref": c.entity_ref,
                "conflict_type": c.conflict_type,
                "description": c.description,
                "source_a": c.source_a,
                "source_b": c.source_b,
                "status": c.status,
            }
            for c in rows
        ]
    }


@router.get("/api/research/methodology")
def get_methodology():
    settings = get_settings()
    return {
        "version": settings.default_methodology_version,
        "player_weights": FIXED_WEIGHTS,
        "overlap_disclosure": WINDOW_OVERLAP_NOTES,
        "team_categories": [
            {"key": k, "label": lbl, "max_points": pts}
            for k, lbl, pts in TEAM_CATEGORIES
        ],
        "tie_breakers": [
            {"order": i + 1, "key": k, "label": lbl}
            for i, (k, lbl) in enumerate(TIE_BREAKER_ORDER)
        ],
        "default_rules": {
            "overseas_xi_limit": settings.default_overseas_xi_limit,
            "overseas_squad_limit": settings.default_overseas_squad_limit,
            "min_squad_size": settings.default_min_squad_size,
            "max_squad_size": settings.default_max_squad_size,
            "min_bowling_options": settings.default_min_bowling_options,
        },
        "source_policy": "Only officially verifiable, legally accessible, non-paywalled open datasets (Cricsheet ODC-By 1.0) are ingested. Unavailable fields remain NULL.",
    }


@router.get("/api/research/validation")
def get_validation_report():
    path = PROCESSED_DATA_DIR / "validation_report.json"
    backtest_path = PROCESSED_DATA_DIR / "backtest_report.json"
    return {
        "factual_validation": json.loads(path.read_text()) if path.exists() else None,
        "model_backtest": json.loads(backtest_path.read_text()) if backtest_path.exists() else None,
    }


@router.post("/api/research/backtest")
def run_backtest_now(db: Session = Depends(get_db)):
    res = backtest_match_models(db, competition_code="IPL")
    out_path = PROCESSED_DATA_DIR / "backtest_report.json"
    out_path.write_text(json.dumps(res, indent=2))
    return res


@router.get("/api/research/venues")
def list_venues(db: Session = Depends(get_db)):
    rows = db.query(Venue).filter(Venue.is_india.is_(True), Venue.matches_count >= 10).order_by(Venue.matches_count.desc()).limit(20).all()
    return {
        "items": [
            {
                "id": v.id,
                "name": v.name,
                "city": v.city,
                "matches_count": v.matches_count,
                "avg_first_innings_score": v.avg_first_innings_score,
                "avg_second_innings_score": v.avg_second_innings_score,
                "avg_run_rate": v.avg_run_rate,
                "chase_win_pct": v.chase_win_pct,
                "pp_run_rate": v.pp_run_rate,
                "mid_run_rate": v.mid_run_rate,
                "death_run_rate": v.death_run_rate,
                "boundary_pct": v.boundary_pct,
                "profile_tag": v.profile_tag,
            }
            for v in rows
        ]
    }


@router.get("/api/research/jobs")
def list_jobs(db: Session = Depends(get_db)):
    rows = db.query(ResearchJob).order_by(ResearchJob.created_at.desc()).limit(20).all()
    return {
        "items": [
            {
                "id": j.id,
                "job_type": j.job_type,
                "status": j.status,
                "progress": j.progress,
                "message": j.message,
                "result_summary": j.result_summary,
                "error": j.error,
                "updated_at": j.updated_at.isoformat() if j.updated_at else None,
            }
            for j in rows
        ]
    }


@router.post("/api/ai/query")
def ai_query(req: AiQueryReq, db: Session = Depends(get_db)):
    return answer_analyst_query(db, query=req.query, session_id=req.session_id)
