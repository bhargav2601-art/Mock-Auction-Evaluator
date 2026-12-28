"""
Data quality, missing-data classification, namesake duplicate detection,
competition classification, sample-size validation, and statistical anomaly detection.

Enforces the strict 4-state missing-data taxonomy:
  - 'no_recorded_matches'
  - 'data_unavailable'
  - 'not_applicable'
  - 'player_not_found'
Never silently conflates unavailable statistics with zero!
"""
from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.analytics_ext import PlayerCaptaincyRecord, PlayerFieldingStat, PlayerNonT20Record
from app.models.match import Competition, Match
from app.models.player import DataConflict, DataSource, Player, PlayerCompetitionStat


def classify_missing_stat_state(
    player_exists: bool,
    matches_in_scope: Optional[int],
    stat_value: Any,
    applicable: bool = True,
) -> str:
    """Return exact 4-state classification instead of treating missing as zero."""
    if not player_exists:
        return "player_not_found"
    if not applicable:
        return "not_applicable"
    if matches_in_scope is not None and matches_in_scope == 0:
        return "no_recorded_matches"
    if stat_value is None:
        return "data_unavailable"
    return "available"


def detect_statistical_anomalies(db: Session, limit: int = 30) -> list[dict[str, Any]]:
    """Flag implausible stat rows requiring human/source review (never silently overwrite)."""
    anomalies: list[dict[str, Any]] = []
    rows = (
        db.query(PlayerCompetitionStat, Player.official_name)
        .join(Player, Player.id == PlayerCompetitionStat.player_id)
        .filter(PlayerCompetitionStat.window_type == "career_t20")
        .all()
    )
    for st, name in rows:
        if (st.balls_faced or 0) >= 20 and st.bat_sr is not None and st.bat_sr > 260.0:
            anomalies.append({
                "player_id": st.player_id,
                "player_name": name,
                "metric": "bat_sr",
                "value": round(st.bat_sr, 2),
                "sample": st.balls_faced,
                "flag": "extreme_strike_rate",
                "note": f"SR {st.bat_sr:.1f} over {st.balls_faced} balls — verify against scorecard.",
            })
        if (st.balls_bowled or 0) >= 30 and st.bowl_econ is not None and (st.bowl_econ > 16.0 or st.bowl_econ < 3.0):
            anomalies.append({
                "player_id": st.player_id,
                "player_name": name,
                "metric": "bowl_econ",
                "value": round(st.bowl_econ, 2),
                "sample": st.balls_bowled,
                "flag": "extreme_economy",
                "note": f"Economy {st.bowl_econ:.2f} over {st.balls_bowled} balls — verify against scorecard.",
            })
    return anomalies[:limit]


def detect_namesake_collisions(db: Session, limit: int = 50) -> list[dict[str, Any]]:
    """Identify distinct cricsheet_id records sharing the exact same normalized name."""
    groups = (
        db.query(
            func.lower(func.trim(Player.official_name)).label("nm"),
            func.count(Player.id).label("cnt"),
        )
        .group_by(func.lower(func.trim(Player.official_name)))
        .having(func.count(Player.id) > 1)
        .order_by(func.count(Player.id).desc())
        .limit(limit)
        .all()
    )
    out = []
    for nm, cnt in groups:
        matches = (
            db.query(Player.id, Player.official_name, Player.cricsheet_id, Player.nationality, Player.total_t20_matches, Player.primary_role)
            .filter(func.lower(func.trim(Player.official_name)) == nm)
            .order_by(Player.total_t20_matches.desc())
            .all()
        )
        out.append({
            "name_key": nm,
            "count": int(cnt),
            "records": [
                {
                    "player_id": r.id,
                    "official_name": r.official_name,
                    "cricsheet_id": r.cricsheet_id,
                    "nationality": r.nationality,
                    "total_t20_matches": r.total_t20_matches,
                    "primary_role": r.primary_role,
                }
                for r in matches
            ],
            "policy": "Kept separate by unique cricsheet_id — never silently merged.",
        })
    return out


def build_data_quality_report(db: Session) -> dict[str, Any]:
    total_players = db.query(func.count(Player.id)).scalar() or 0
    total_matches = db.query(func.count(Match.id)).scalar() or 0

    def _filled(col) -> int:
        return db.query(func.count(Player.id)).filter(col.isnot(None), col != "").scalar() or 0

    bat_hand = _filled(Player.batting_hand)
    bowl_style = _filled(Player.bowling_style)
    bowl_fam = _filled(Player.bowling_family)
    nat_known = _filled(Player.nationality)
    espn_linked = _filled(Player.espn_id)

    fielding_players = db.query(func.count(func.distinct(PlayerFieldingStat.player_id))).filter(
        PlayerFieldingStat.competition_code == "ALL_T20"
    ).scalar() or 0
    captaincy_players = db.query(func.count(func.distinct(PlayerCaptaincyRecord.player_id))).scalar() or 0
    non_t20_players = db.query(func.count(func.distinct(PlayerNonT20Record.player_id))).scalar() or 0

    # Competition classification (T20 standard vs 100-ball separate!)
    comps = db.query(Competition).order_by(Competition.is_non_standard_format.asc(), Competition.code.asc()).all()
    comp_counts = dict(
        db.query(Match.competition_code, func.count(Match.id)).group_by(Match.competition_code).all()
    )
    comp_cutoffs = dict(
        db.query(Match.competition_code, func.max(Match.match_date)).group_by(Match.competition_code).all()
    )
    sources = db.query(DataSource).order_by(DataSource.matches_ingested.desc()).all()
    conflicts = db.query(func.count(DataConflict.id)).filter(DataConflict.status == "open").scalar() or 0

    return {
        "players_total": total_players,
        "matches_total": total_matches,
        "open_conflicts": conflicts,
        "completeness": {
            "espn_id_linked": {"count": espn_linked, "pct": round(espn_linked * 100 / max(1, total_players), 1), "status": "verified"},
            "nationality_known": {"count": nat_known, "pct": round(nat_known * 100 / max(1, total_players), 1), "status": "partial"},
            "fielding_records": {"count": fielding_players, "pct": round(fielding_players * 100 / max(1, total_players), 1), "status": "verified"},
            "batting_hand_known": {"count": bat_hand, "pct": round(bat_hand * 100 / max(1, total_players), 1), "status": "verified" if bat_hand > 0 else "data_unavailable"},
            "bowling_family_known": {"count": bowl_fam, "pct": round(bowl_fam * 100 / max(1, total_players), 1), "status": "verified" if bowl_fam > 0 else "data_unavailable"},
            "bowling_style_known": {"count": bowl_style, "pct": round(bowl_style * 100 / max(1, total_players), 1), "status": "verified" if bowl_style > 0 else "data_unavailable"},
            "captaincy_records": {"count": captaincy_players, "pct": round(captaincy_players * 100 / max(1, total_players), 1), "status": "verified" if captaincy_players > 0 else "data_unavailable"},
            "non_t20_records": {"count": non_t20_players, "pct": round(non_t20_players * 100 / max(1, total_players), 1), "status": "verified" if non_t20_players > 0 else "data_unavailable"},
        },
        "competitions": [
            {
                "code": c.code,
                "name": c.name,
                "format_type": c.format_type,
                "classification": "non_standard_format" if c.is_non_standard_format else "standard_t20",
                "matches_ingested": int(comp_counts.get(c.code, 0)),
                "cutoff_date": str(comp_cutoffs[c.code]) if comp_cutoffs.get(c.code) else None,
            }
            for c in comps
        ],
        "sources_reliability": [
            {
                "code": s.code,
                "name": s.name,
                "freshness_status": "static_snapshot",
                "reliability_score": s.reliability_score,
                "cutoff_date": str(s.statistical_cutoff_date) if s.statistical_cutoff_date else None,
                "matches_ingested": s.matches_ingested,
                "verification_status": s.verification_status,
                "missing_data_notes": s.missing_data_notes,
            }
            for s in sources
        ],
        "namesake_collisions": detect_namesake_collisions(db, limit=25),
        "statistical_anomalies": detect_statistical_anomalies(db, limit=25),
        "missing_state_taxonomy": [
            "no_recorded_matches",
            "data_unavailable",
            "not_applicable",
            "player_not_found",
        ],
    }
