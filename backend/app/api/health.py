from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.cache import cache
from app.config import get_settings
from app.database import get_db
from app.models import AuctionSession, DataSource, Match, Player, Venue

router = APIRouter(tags=["Health & Overview"])


def _build_health_payload(db: Session, response: Response):
    settings = get_settings()
    db_ok = False
    players_count = 0
    matches_count = 0
    db_error = None
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        players_count = db.query(func.count(Player.id)).scalar() or 0
        matches_count = db.query(func.count(Match.id)).scalar() or 0
    except Exception as exc:
        db_error = str(exc)
        response.status_code = 503

    data_ready = db_ok and players_count > 0 and matches_count > 0
    return {
        "status": "ok" if db_ok else "degraded",
        "db_ok": db_ok,
        "data_ready": data_ready,
        "players_count": players_count,
        "matches_count": matches_count,
        "db_error": db_error,
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "methodology_version": "IPL-SI-v2.0",
        "available_methodologies": ["IPL-SI-v1.0", "IPL-SI-v2.0"],
        "cache_backend": cache.backend,
        "db_dialect": db.bind.dialect.name if db.bind else "unknown",
        "cors_origins_configured": settings.cors_origin_list,
        "cors_origin_regex_enabled": bool(settings.cors_origin_regex),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/api/health")
def health_check(response: Response, db: Session = Depends(get_db)):
    return _build_health_payload(db, response)


@router.get("/health")
def root_health_check(response: Response, db: Session = Depends(get_db)):
    """Alias for PaaS health probes (Render / Railway / Cloud Run)."""
    return _build_health_payload(db, response)


@router.get("/api/overview")
def dashboard_overview(db: Session = Depends(get_db)):
    cached = cache.get("overview:v1")
    if cached is not None:
        return cached

    players_count = db.query(func.count(Player.id)).scalar() or 0
    rated_players = db.query(func.count(Player.id)).filter(Player.overall_rating.isnot(None)).scalar() or 0
    ipl_players = db.query(func.count(Player.id)).filter(Player.total_ipl_matches > 0).scalar() or 0
    matches_count = db.query(func.count(Match.id)).scalar() or 0
    venues_count = db.query(func.count(Venue.id)).scalar() or 0
    sources = db.query(DataSource).order_by(DataSource.matches_ingested.desc()).all()
    latest_cutoff = max((s.statistical_cutoff_date for s in sources if s.statistical_cutoff_date), default=None)

    sessions = db.query(AuctionSession).order_by(AuctionSession.updated_at.desc()).limit(5).all()
    recent_sessions = []
    for s in sessions:
        latest_snap = max(s.snapshots, key=lambda x: x.id) if s.snapshots else None
        winner_name = None
        winner_score = None
        if latest_snap:
            w = next((te for te in latest_snap.team_evaluations if te.rank == 1), None)
            if w:
                winner_name = w.team_name
                winner_score = round(w.total_score, 2)
        recent_sessions.append({
            "id": s.id,
            "name": s.name,
            "season_label": s.season_label,
            "status": s.status,
            "is_sample_demo": s.is_sample_demo,
            "team_count": len(s.teams),
            "winner_name": winner_name,
            "winner_score": winner_score,
            "snapshot_id": latest_snap.id if latest_snap else None,
        })

    top_players = (
        db.query(Player)
        .filter(Player.overall_rating.isnot(None), Player.total_t20_matches >= 25)
        .order_by(Player.overall_rating.desc())
        .limit(8)
        .all()
    )

    payload = {
        "stats": {
            "players_total": players_count,
            "players_rated": rated_players,
            "ipl_players": ipl_players,
            "matches_ingested": matches_count,
            "venues_count": venues_count,
            "sources_count": len(sources),
            "statistical_cutoff_date": str(latest_cutoff) if latest_cutoff else None,
        },
        "recent_sessions": recent_sessions,
        "top_players": [
            {
                "id": p.id,
                "official_name": p.official_name,
                "primary_role": p.primary_role,
                "is_overseas": p.is_overseas,
                "nationality": p.nationality,
                "overall_rating": round(p.overall_rating, 2) if p.overall_rating else None,
                "recent_form_rating": round(p.recent_form_rating, 2) if p.recent_form_rating else None,
                "data_confidence": p.data_confidence,
                "total_t20_matches": p.total_t20_matches,
                "total_ipl_matches": p.total_ipl_matches,
            }
            for p in top_players
        ],
        "sources_freshness": [
            {
                "code": src.code,
                "name": src.name,
                "format_type": src.format_type,
                "matches_ingested": src.matches_ingested,
                "cutoff_date": str(src.statistical_cutoff_date) if src.statistical_cutoff_date else None,
                "license": src.license,
                "verification_status": src.verification_status,
            }
            for src in sources[:10]
        ],
    }
    cache.set("overview:v1", payload, ttl=60)
    return payload
