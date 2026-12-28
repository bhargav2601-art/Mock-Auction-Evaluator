from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Player,
    PlayerCompetitionStat,
    PlayerMatchPerformance,
    PlayerMatchup,
    PlayerSeasonStat,
)
from app.services.identity_resolver import normalize_name

router = APIRouter(prefix="/api/players", tags=["Players & Analytics"])


def _serialize_player_summary(p: Player) -> dict:
    return {
        "id": p.id,
        "cricsheet_id": p.cricsheet_id,
        "espn_id": p.espn_id,
        "official_name": p.official_name,
        "unique_name": p.unique_name,
        "nationality": p.nationality,
        "is_indian": p.is_indian,
        "is_overseas": p.is_overseas,
        "is_capped": p.is_capped,
        "primary_role": p.primary_role,
        "secondary_role": p.secondary_role,
        "batting_band": p.batting_band,
        "typical_batting_position": p.typical_batting_position,
        "is_wicketkeeper": p.is_wicketkeeper,
        "is_active_recent": p.is_active_recent,
        "overall_rating": round(p.overall_rating, 2) if p.overall_rating is not None else None,
        "proven_rating": round(p.proven_rating, 2) if p.proven_rating is not None else None,
        "potential_rating": round(p.potential_rating, 2) if p.potential_rating is not None else None,
        "batting_rating": round(p.batting_rating, 2) if p.batting_rating is not None else None,
        "bowling_rating": round(p.bowling_rating, 2) if p.bowling_rating is not None else None,
        "recent_form_rating": round(p.recent_form_rating, 2) if p.recent_form_rating is not None else None,
        "rating_uncertainty": p.rating_uncertainty,
        "data_confidence": p.data_confidence,
        "total_t20_matches": p.total_t20_matches,
        "total_ipl_matches": p.total_ipl_matches,
        "total_t20i_matches": p.total_t20i_matches,
        "last_match_date": str(p.last_match_date) if p.last_match_date else None,
    }


@router.get("")
def list_players(
    q: Optional[str] = Query(None, max_length=120),
    role: Optional[str] = None,
    overseas: Optional[bool] = None,
    capped: Optional[bool] = None,
    active_only: bool = False,
    min_matches: int = Query(0, ge=0),
    sort_by: str = Query("overall_rating", pattern="^(overall_rating|batting_rating|bowling_rating|recent_form_rating|total_t20_matches|total_ipl_matches|official_name)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(Player)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        query = query.filter(or_(Player.official_name.ilike(pat), Player.unique_name.ilike(pat)))
    if role and role != "all":
        query = query.filter(Player.primary_role == role)
    if overseas is not None:
        query = query.filter(Player.is_overseas == overseas)
    if capped is not None:
        query = query.filter(Player.is_capped == capped)
    if active_only:
        query = query.filter(Player.is_active_recent.is_(True))
    if min_matches > 0:
        query = query.filter(Player.total_t20_matches >= min_matches)

    total = query.count()
    col = getattr(Player, sort_by)
    if sort_by == "official_name":
        query = query.order_by(col.asc())
    else:
        query = query.order_by(col.desc().nullslast(), Player.total_t20_matches.desc())

    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_player_summary(p) for p in rows],
    }


@router.get("/autocomplete")
def autocomplete_players(
    q: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(12, ge=1, le=30),
    db: Session = Depends(get_db),
):
    pat = f"%{q.strip()}%"
    rows = (
        db.query(Player)
        .filter(or_(Player.official_name.ilike(pat), Player.unique_name.ilike(pat)))
        .order_by(Player.is_active_recent.desc(), Player.total_ipl_matches.desc(), Player.total_t20_matches.desc())
        .limit(limit)
        .all()
    )
    # Explicitly flag ambiguous duplicate names!
    norm_counts: dict[str, int] = {}
    for r in rows:
        n = normalize_name(r.official_name)
        norm_counts[n] = norm_counts.get(n, 0) + 1
    out = []
    for r in rows:
        d = _serialize_player_summary(r)
        d["is_ambiguous_name"] = norm_counts[normalize_name(r.official_name)] > 1
        out.append(d)
    return {"items": out}


@router.get("/{player_id}")
def get_player_detail(player_id: int, db: Session = Depends(get_db)):
    p = db.get(Player, player_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Player not found")

    comp_stats = (
        db.query(PlayerCompetitionStat)
        .filter(PlayerCompetitionStat.player_id == p.id)
        .all()
    )
    seasons = (
        db.query(PlayerSeasonStat)
        .filter(PlayerSeasonStat.player_id == p.id)
        .order_by(PlayerSeasonStat.season.asc(), PlayerSeasonStat.competition_code.asc())
        .all()
    )
    recent_matches = (
        db.query(PlayerMatchPerformance)
        .filter(PlayerMatchPerformance.player_id == p.id)
        .order_by(PlayerMatchPerformance.match_date.desc())
        .limit(15)
        .all()
    )
    # Top matchups as batter and as bowler
    bat_matchups_raw = (
        db.query(PlayerMatchup, Player.official_name)
        .join(Player, Player.id == PlayerMatchup.bowler_id)
        .filter(PlayerMatchup.batter_id == p.id)
        .order_by(PlayerMatchup.balls.desc())
        .limit(8)
        .all()
    )
    bowl_matchups_raw = (
        db.query(PlayerMatchup, Player.official_name)
        .join(Player, Player.id == PlayerMatchup.batter_id)
        .filter(PlayerMatchup.bowler_id == p.id)
        .order_by(PlayerMatchup.balls.desc())
        .limit(8)
        .all()
    )

    def _ser_stat(s: PlayerCompetitionStat) -> dict:
        return {
            "window_type": s.window_type,
            "competition_code": s.competition_code,
            "format_type": s.format_type,
            "matches": s.matches,
            "bat_innings": s.bat_innings,
            "runs": s.runs,
            "balls_faced": s.balls_faced,
            "highest_score": s.highest_score,
            "fifties": s.fifties,
            "hundreds": s.hundreds,
            "fours": s.fours,
            "sixes": s.sixes,
            "bat_avg": round(s.bat_avg, 2) if s.bat_avg is not None else None,
            "bat_sr": round(s.bat_sr, 2) if s.bat_sr is not None else None,
            "boundary_pct": round(s.boundary_pct, 2) if s.boundary_pct is not None else None,
            "six_pct": round(s.six_pct, 2) if s.six_pct is not None else None,
            "bat_dot_pct": round(s.bat_dot_pct, 2) if s.bat_dot_pct is not None else None,
            "expected_runs_above_bench": s.expected_runs_above_bench,
            "batting_consistency": s.batting_consistency,
            "batting_impact": s.batting_impact,
            "finishing_index": s.finishing_index,
            "phases_bat": {
                "powerplay": {"runs": s.pp_runs, "balls": s.pp_balls, "sr": round(s.pp_runs * 100.0 / s.pp_balls, 1) if s.pp_balls else None, "outs": s.pp_outs},
                "middle": {"runs": s.mid_runs, "balls": s.mid_balls, "sr": round(s.mid_runs * 100.0 / s.mid_balls, 1) if s.mid_balls else None, "outs": s.mid_outs},
                "death": {"runs": s.death_runs, "balls": s.death_balls, "sr": round(s.death_runs * 100.0 / s.death_balls, 1) if s.death_balls else None, "outs": s.death_outs},
            },
            "situational_bat": {
                "chases": {"runs": s.chase_runs, "balls": s.chase_balls, "sr": round(s.chase_runs * 100.0 / s.chase_balls, 1) if s.chase_balls else None},
                "india": {"runs": s.india_bat_runs, "balls": s.india_bat_balls, "sr": round(s.india_bat_runs * 100.0 / s.india_bat_balls, 1) if s.india_bat_balls else None},
                "knockouts": {"runs": s.pressure_bat_runs, "balls": s.pressure_bat_balls, "sr": round(s.pressure_bat_runs * 100.0 / s.pressure_bat_balls, 1) if s.pressure_bat_balls else None},
            },
            "bowl_innings": s.bowl_innings,
            "balls_bowled": s.balls_bowled,
            "runs_conceded": s.runs_conceded,
            "wickets": s.wickets,
            "bowl_avg": round(s.bowl_avg, 2) if s.bowl_avg is not None else None,
            "bowl_econ": round(s.bowl_econ, 2) if s.bowl_econ is not None else None,
            "bowl_sr": round(s.bowl_sr, 2) if s.bowl_sr is not None else None,
            "bowl_dot_pct": round(s.bowl_dot_pct, 2) if s.bowl_dot_pct is not None else None,
            "bowl_boundary_pct": round(s.bowl_boundary_pct, 2) if s.bowl_boundary_pct is not None else None,
            "runs_prevented": s.runs_prevented,
            "wicket_consistency": s.wicket_consistency,
            "bowling_impact": s.bowling_impact,
            "phases_bowl": {
                "powerplay": {"balls": s.pp_bowl_balls, "runs": s.pp_bowl_runs, "wkts": s.pp_bowl_wkts, "econ": round(s.pp_bowl_runs * 6.0 / s.pp_bowl_balls, 2) if s.pp_bowl_balls else None},
                "middle": {"balls": s.mid_bowl_balls, "runs": s.mid_bowl_runs, "wkts": s.mid_bowl_wkts, "econ": round(s.mid_bowl_runs * 6.0 / s.mid_bowl_balls, 2) if s.mid_bowl_balls else None},
                "death": {"balls": s.death_bowl_balls, "runs": s.death_bowl_runs, "wkts": s.death_bowl_wkts, "econ": round(s.death_bowl_runs * 6.0 / s.death_bowl_balls, 2) if s.death_bowl_balls else None},
            },
            "situational_bowl": {
                "india": {"balls": s.india_bowl_balls, "runs": s.india_bowl_runs, "wkts": s.india_bowl_wkts, "econ": round(s.india_bowl_runs * 6.0 / s.india_bowl_balls, 2) if s.india_bowl_balls else None},
                "knockouts": {"balls": s.pressure_bowl_balls, "runs": s.pressure_bowl_runs, "wkts": s.pressure_bowl_wkts, "econ": round(s.pressure_bowl_runs * 6.0 / s.pressure_bowl_balls, 2) if s.pressure_bowl_balls else None},
            },
            "source_code": s.source_code,
        }

    detail = _serialize_player_summary(p)
    detail.update({
        "date_of_birth": str(p.date_of_birth) if p.date_of_birth else None,
        "batting_hand": p.batting_hand,
        "bowling_style": p.bowling_style,
        "availability_status": p.availability_status,
        "availability_note": p.availability_note,
        "capped_status_source": p.capped_status_source,
        "rating_breakdown": p.rating_breakdown,
        "missing_fields": p.missing_fields or [],
        "source_references": p.source_references or [],
        "aliases": [a.alias_name for a in p.aliases],
        "windows": {s.window_type: _ser_stat(s) for s in comp_stats if not s.window_type.startswith("comp:")},
        "competitions": [_ser_stat(s) for s in comp_stats if s.window_type.startswith("comp:")],
        "season_timeline": [
            {
                "competition_code": s.competition_code,
                "season": s.season,
                "matches": s.matches,
                "runs": s.runs,
                "bat_sr": round(s.bat_sr, 1) if s.bat_sr is not None else None,
                "bat_avg": round(s.bat_avg, 1) if s.bat_avg is not None else None,
                "wickets": s.wickets,
                "bowl_econ": round(s.bowl_econ, 2) if s.bowl_econ is not None else None,
            }
            for s in seasons
        ],
        "recent_matches": [
            {
                "match_date": str(m.match_date) if m.match_date else None,
                "competition_code": m.competition_code,
                "team": m.team,
                "runs": m.runs_scored,
                "balls": m.balls_faced,
                "fours": m.fours,
                "sixes": m.sixes,
                "dismissed": m.dismissed,
                "balls_bowled": m.balls_bowled,
                "runs_conceded": m.runs_conceded,
                "wickets": m.wickets,
            }
            for m in recent_matches
        ],
        "matchups_as_batter": [
            {
                "opponent": name, "balls": m.balls, "runs": m.runs, "dismissals": m.dismissals,
                "sr": round(m.runs * 100.0 / m.balls, 1) if m.balls else None,
            }
            for m, name in bat_matchups_raw
        ],
        "matchups_as_bowler": [
            {
                "opponent": name, "balls": m.balls, "runs": m.runs, "dismissals": m.dismissals,
                "econ": round(m.runs * 6.0 / m.balls, 2) if m.balls else None,
            }
            for m, name in bowl_matchups_raw
        ],
    })
    return detail
