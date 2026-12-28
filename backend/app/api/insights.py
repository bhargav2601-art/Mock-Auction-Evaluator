"""
API endpoints for all upgraded supplementary analytics, data-provider orchestration,
data-quality transparency, and verified metadata/captaincy/non-T20 imports.

All 8 required dashboard comparison sections are exposed cleanly at:
  GET /api/insights/evaluations/{snapshot_id}
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.analytics_ext import (
    PlayerCaptaincyRecord,
    PlayerFieldingStat,
    PlayerHandStyleCache,
    PlayerNonT20Record,
    ProviderSyncLog,
)
from app.models.auction import EvaluationSnapshot
from app.models.player import DataSource, Player
from app.services.data_providers import get_provider_registry
from app.services.data_quality import build_data_quality_report, classify_missing_stat_state
from app.services.supplementary_analytics import (
    SCORING_VERSIONS,
    analyze_lhb_rhb_combination,
    analyze_non_t20_evidence,
    analyze_player_captaincy,
    analyze_player_fielding,
    analyze_player_pace_spin,
)
from app.services.verification_engine import verify_supplementary_bundle

router = APIRouter(prefix="/api/insights", tags=["Supplementary Analytics, Providers & Data Quality"])


class MetadataImportItem(BaseModel):
    player_id: int
    batting_hand: Optional[str] = Field(None, pattern="^(LHB|RHB)$")
    bowling_style: Optional[str] = None
    bowling_family: Optional[str] = Field(None, pattern="^(pace|spin|none)$")
    date_of_birth: Optional[date] = None
    source_code: str = "verified_manual_import"
    source_url: Optional[str] = None


class CaptaincyImportItem(BaseModel):
    player_id: int
    competition_code: str = "IPL"
    matches_captained: int = Field(..., ge=0)
    wins: int = Field(0, ge=0)
    losses: int = Field(0, ge=0)
    no_results: int = Field(0, ge=0)
    knockout_matches: int = Field(0, ge=0)
    knockout_wins: int = Field(0, ge=0)
    chase_matches: int = Field(0, ge=0)
    chase_wins: int = Field(0, ge=0)
    defend_matches: int = Field(0, ge=0)
    defend_wins: int = Field(0, ge=0)
    tactical_notes: Optional[str] = None
    source_code: str = "verified_captaincy_import"
    source_url: Optional[str] = None


class NonT20ImportItem(BaseModel):
    player_id: int
    format_type: str = Field(..., pattern="^(FC_RANJI|LIST_A_VHT|U19|INDIA_A|TEST|ODI|OTHER_DOMESTIC)$")
    competition_name: str
    season: str = "career"
    matches: int = Field(0, ge=0)
    innings: int = Field(0, ge=0)
    runs: Optional[int] = Field(None, ge=0)
    bat_avg: Optional[float] = Field(None, ge=0)
    bat_sr: Optional[float] = Field(None, ge=0)
    fifties: Optional[int] = Field(None, ge=0)
    hundreds: Optional[int] = Field(None, ge=0)
    wickets: Optional[int] = Field(None, ge=0)
    bowl_avg: Optional[float] = Field(None, ge=0)
    bowl_econ: Optional[float] = Field(None, ge=0)
    source_code: str = "verified_non_t20_import"
    source_url: Optional[str] = None


@router.get("/data-quality")
def get_data_quality(db: Session = Depends(get_db)):
    return build_data_quality_report(db)


@router.get("/providers")
def get_providers_status(db: Session = Depends(get_db)):
    registry = get_provider_registry()
    logs = db.query(ProviderSyncLog).order_by(ProviderSyncLog.id.desc()).limit(20).all()
    return {
        "providers": registry.list_status(db),
        "sync_logs": [
            {
                "id": l.id,
                "provider_code": l.provider_code,
                "status": l.status,
                "freshness_status": l.freshness_status,
                "records_updated": l.records_updated,
                "records_skipped": l.records_skipped,
                "error": l.error,
                "started_at": l.started_at.isoformat() if l.started_at else None,
                "completed_at": l.completed_at.isoformat() if l.completed_at else None,
            }
            for l in logs
        ],
    }


@router.post("/providers/sync")
def trigger_provider_sync(db: Session = Depends(get_db)):
    return get_provider_registry().sync_all(db)


@router.post("/player-metadata/import")
def import_player_metadata(items: list[MetadataImportItem], db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    updated, skipped = 0, 0
    for it in items:
        p = db.get(Player, it.player_id)
        if not p:
            skipped += 1
            continue
        if it.batting_hand:
            p.batting_hand = it.batting_hand
        if it.bowling_style:
            p.bowling_style = it.bowling_style
        if it.bowling_family:
            p.bowling_family = it.bowling_family
        if it.date_of_birth:
            p.date_of_birth = it.date_of_birth
        cache_row = db.query(PlayerHandStyleCache).filter(PlayerHandStyleCache.player_id == p.id).first()
        if not cache_row:
            cache_row = PlayerHandStyleCache(player_id=p.id, source_code=it.source_code)
            db.add(cache_row)
        cache_row.batting_hand = p.batting_hand
        cache_row.bowling_style = p.bowling_style
        cache_row.bowling_family = p.bowling_family
        cache_row.date_of_birth = p.date_of_birth
        cache_row.source_code = it.source_code
        cache_row.source_url = it.source_url
        cache_row.freshness_status = "cached"
        cache_row.verification_status = "verified"
        cache_row.retrieved_at = now
        updated += 1
    db.commit()
    return {"updated": updated, "skipped": skipped}


@router.post("/captaincy/import")
def import_captaincy_records(items: list[CaptaincyImportItem], db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    saved, skipped = 0, 0
    for it in items:
        p = db.get(Player, it.player_id)
        if not p:
            skipped += 1
            continue
        decided = it.wins + it.losses
        win_pct = round(it.wins * 100.0 / decided, 2) if decided > 0 else None
        row = (
            db.query(PlayerCaptaincyRecord)
            .filter(
                PlayerCaptaincyRecord.player_id == p.id,
                PlayerCaptaincyRecord.competition_code == it.competition_code,
                PlayerCaptaincyRecord.source_code == it.source_code,
            )
            .first()
        )
        if not row:
            row = PlayerCaptaincyRecord(
                player_id=p.id,
                competition_code=it.competition_code,
                source_code=it.source_code,
            )
            db.add(row)
        row.matches_captained = it.matches_captained
        row.wins = it.wins
        row.losses = it.losses
        row.no_results = it.no_results
        row.win_pct = win_pct
        row.knockout_matches = it.knockout_matches
        row.knockout_wins = it.knockout_wins
        row.chase_matches = it.chase_matches
        row.chase_wins = it.chase_wins
        row.defend_matches = it.defend_matches
        row.defend_wins = it.defend_wins
        row.tactical_notes = it.tactical_notes
        row.source_url = it.source_url
        row.verification_status = "verified"
        row.updated_at = now
        saved += 1
    db.commit()
    return {"saved": saved, "skipped": skipped}


@router.post("/non-t20/import")
def import_non_t20_records(items: list[NonT20ImportItem], db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    saved, skipped = 0, 0
    for it in items:
        p = db.get(Player, it.player_id)
        if not p:
            skipped += 1
            continue
        row = (
            db.query(PlayerNonT20Record)
            .filter(
                PlayerNonT20Record.player_id == p.id,
                PlayerNonT20Record.format_type == it.format_type,
                PlayerNonT20Record.competition_name == it.competition_name,
                PlayerNonT20Record.season == it.season,
                PlayerNonT20Record.source_code == it.source_code,
            )
            .first()
        )
        if not row:
            row = PlayerNonT20Record(
                player_id=p.id,
                format_type=it.format_type,
                competition_name=it.competition_name,
                season=it.season,
                source_code=it.source_code,
            )
            db.add(row)
        row.matches = it.matches
        row.innings = it.innings
        row.runs = it.runs
        row.bat_avg = it.bat_avg
        row.bat_sr = it.bat_sr
        row.fifties = it.fifties
        row.hundreds = it.hundreds
        row.wickets = it.wickets
        row.bowl_avg = it.bowl_avg
        row.bowl_econ = it.bowl_econ
        row.source_url = it.source_url
        row.verification_status = "verified"
        row.retrieved_at = now
        saved += 1
    db.commit()
    return {"saved": saved, "skipped": skipped}


@router.get("/players/{player_id}")
def get_player_insights(player_id: int, db: Session = Depends(get_db)):
    p = db.get(Player, player_id)
    if not p:
        raise HTTPException(status_code=404, detail="Player not found")
    f_row = (
        db.query(PlayerFieldingStat)
        .filter(PlayerFieldingStat.player_id == p.id, PlayerFieldingStat.competition_code == "ALL_T20")
        .first()
    )
    cap_rows = db.query(PlayerCaptaincyRecord).filter(PlayerCaptaincyRecord.player_id == p.id).all()
    nt_rows = db.query(PlayerNonT20Record).filter(PlayerNonT20Record.player_id == p.id).all()
    return {
        "player_id": p.id,
        "official_name": p.official_name,
        "nationality": p.nationality,
        "primary_role": p.primary_role,
        "batting_hand": p.batting_hand,
        "bowling_style": p.bowling_style,
        "bowling_family": p.bowling_family,
        "missing_states": {
            "ipl_matches": classify_missing_stat_state(True, p.total_ipl_matches, p.total_ipl_matches),
            "t20i_matches": classify_missing_stat_state(True, p.total_t20i_matches, p.total_t20i_matches),
            "nationality": classify_missing_stat_state(True, p.total_t20_matches, p.nationality),
            "batting_hand": classify_missing_stat_state(True, p.total_t20_matches, p.batting_hand),
            "bowling_family": classify_missing_stat_state(True, p.total_t20_matches, p.bowling_family),
        },
        "fielding": analyze_player_fielding(f_row, player_exists=True),
        "captaincy": analyze_player_captaincy(cap_rows, player_exists=True),
        "pace_vs_spin": analyze_player_pace_spin(db, p.id),
        "domestic_non_t20": analyze_non_t20_evidence(nt_rows),
        "freshness_status": "static_snapshot",
    }


@router.get("/evaluations/{snapshot_id}")
def get_evaluation_insights(snapshot_id: int, db: Session = Depends(get_db)):
    snap = db.get(EvaluationSnapshot, snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Evaluation snapshot not found")

    teams_sorted = sorted(snap.team_evaluations, key=lambda x: x.rank)
    all_pids = {
        int(p["id"])
        for te in teams_sorted
        for p in (te.frozen_squad_players or [])
        if p.get("id") is not None
    }
    players_db = {p.id: p for p in db.query(Player).filter(Player.id.in_(all_pids)).all()} if all_pids else {}
    field_db = {
        r.player_id: r
        for r in db.query(PlayerFieldingStat)
        .filter(PlayerFieldingStat.player_id.in_(all_pids), PlayerFieldingStat.competition_code == "ALL_T20")
        .all()
    } if all_pids else {}
    cap_db: dict[int, list[PlayerCaptaincyRecord]] = {}
    for r in db.query(PlayerCaptaincyRecord).filter(PlayerCaptaincyRecord.player_id.in_(all_pids)).all() if all_pids else []:
        cap_db.setdefault(r.player_id, []).append(r)
    nt_db: dict[int, list[PlayerNonT20Record]] = {}
    for r in db.query(PlayerNonT20Record).filter(PlayerNonT20Record.player_id.in_(all_pids)).all() if all_pids else []:
        nt_db.setdefault(r.player_id, []).append(r)

    team_insights: list[dict[str, Any]] = []
    for te in teams_sorted:
        bal_xi = (te.playing_xis or {}).get("balanced", {})
        xi_raw = bal_xi.get("playing_xi") or []
        squad_raw = te.frozen_squad_players or []

        # Enrich XI with latest verified batting_hand & bowling_family without mutating snapshot!
        xi_enriched = []
        for p in xi_raw:
            pdb = players_db.get(p.get("id"))
            xi_enriched.append({
                **p,
                "batting_hand": pdb.batting_hand if pdb else p.get("batting_hand"),
                "bowling_family": pdb.bowling_family if pdb else p.get("bowling_family"),
            })

        # A. Fielding comparison
        f_players = []
        f_ratings = []
        tot_catches, tot_ro_d, tot_ro_a, tot_st = 0, 0, 0, 0
        for p in xi_enriched:
            fa = analyze_player_fielding(field_db.get(p.get("id")), player_exists=True)
            f_players.append({"player_id": p.get("id"), "player_name": p.get("official_name"), **fa})
            if fa["fielding_rating_10"] is not None:
                f_ratings.append(fa["fielding_rating_10"])
            tot_catches += fa["catches"] or 0
            tot_ro_d += fa["run_outs_direct"] or 0
            tot_ro_a += fa["run_outs_assisted"] or 0
            tot_st += fa["stumpings"] or 0
        team_field_rating = round(sum(f_ratings) / len(f_ratings), 2) if f_ratings else None

        # B. Captaincy comparison
        cap_candidates = []
        for p in squad_raw:
            pid = p.get("id")
            if p.get("is_captain") or cap_db.get(pid):
                ca = analyze_player_captaincy(cap_db.get(pid, []), player_exists=True)
                cap_candidates.append({
                    "player_id": pid,
                    "player_name": p.get("official_name"),
                    "is_designated_captain": bool(p.get("is_captain")),
                    **ca,
                })

        # C. LHB/RHB combo
        lhb_rhb = analyze_lhb_rhb_combination(xi_enriched)

        # D. Pace vs spin matchups (batters in XI)
        ps_players = []
        pace_strong, spin_strong, pace_vuln, spin_vuln = 0, 0, 0, 0
        for p in xi_enriched[:8]:
            pid = p.get("id")
            if pid is None:
                continue
            ps = analyze_player_pace_spin(db, pid)
            ps_players.append({"player_id": pid, "player_name": p.get("official_name"), **ps})
            if ps["vs_pace"]["label"] == "strong":
                pace_strong += 1
            elif ps["vs_pace"]["label"] == "vulnerable":
                pace_vuln += 1
            if ps["vs_spin"]["label"] == "strong":
                spin_strong += 1
            elif ps["vs_spin"]["label"] == "vulnerable":
                spin_vuln += 1

        # E. Domestic / Non-T20 supporting evidence
        nt_entries = []
        for p in squad_raw:
            recs = nt_db.get(p.get("id"), [])
            if recs:
                nt_entries.append({
                    "player_id": p.get("id"),
                    "player_name": p.get("official_name"),
                    **analyze_non_t20_evidence(recs),
                })

        # F. Player data completeness across squad
        n_sq = max(1, len(squad_raw))
        nat_ok = sum(1 for p in squad_raw if (players_db.get(p.get("id")) and players_db[p["id"]].nationality))
        hand_ok = sum(1 for p in squad_raw if (players_db.get(p.get("id")) and players_db[p["id"]].batting_hand))
        bfam_ok = sum(1 for p in squad_raw if (players_db.get(p.get("id")) and players_db[p["id"]].bowling_family))
        fld_ok = sum(1 for p in squad_raw if field_db.get(p.get("id")) is not None)
        t20_ok = sum(1 for p in squad_raw if int(p.get("total_t20_matches") or 0) > 0)

        # H. Player strengths & weaknesses summary (proven stats vs gaps)
        sw_players = []
        for p in xi_enriched:
            ovr = float(p.get("overall_rating") or 0)
            bat = p.get("batting_rating")
            bowl = p.get("bowling_rating")
            conf = float(p.get("data_confidence") or 0)
            strengths, weaknesses = [], []
            if bat is not None and bat >= 7.0:
                strengths.append(f"Strong batting impact ({bat:.1f}/10)")
            if bowl is not None and bowl >= 7.0:
                strengths.append(f"High-impact bowling ({bowl:.1f}/10)")
            if float(p.get("recent_form_rating") or 0) >= 7.2:
                strengths.append("Hot recent T20 form")
            if int(p.get("total_ipl_matches") or 0) < 10 and ovr >= 6.5:
                strengths.append("Emerging/uncapped upside without IPL bias")
            if conf < 0.55:
                weaknesses.append(f"Lower data confidence ({conf:.2f})")
            if bat is not None and bat < 5.0 and p.get("primary_role") != "Bowler":
                weaknesses.append(f"Below-benchmark batting output ({bat:.1f}/10)")
            if bowl is not None and bowl < 5.0 and p.get("primary_role") == "Bowler":
                weaknesses.append(f"Below-benchmark bowling output ({bowl:.1f}/10)")
            sw_players.append({
                "player_id": p.get("id"),
                "player_name": p.get("official_name"),
                "role": p.get("primary_role"),
                "overall_rating": round(ovr, 2),
                "confidence": round(conf, 2),
                "strengths": strengths or ["Balanced role contribution"],
                "weaknesses": weaknesses or ["No major verified weakness"],
            })

        team_insights.append({
            "team_id": te.team_id,
            "team_name": te.team_name,
            "team_code": te.team_code,
            "rank": te.rank,
            "original_v1_score": round(te.total_score, 2),
            "is_legal_xi": te.is_legal_xi,
            "fielding": {
                "team_fielding_rating_10": team_field_rating,
                "xi_verified_count": len(f_ratings),
                "totals": {
                    "catches": tot_catches,
                    "run_outs_direct": tot_ro_d,
                    "run_outs_assisted": tot_ro_a,
                    "stumpings": tot_st,
                    "dropped_catches": None,
                },
                "players": f_players,
            },
            "captaincy": {
                "candidates": cap_candidates,
                "status": "verified" if any(c.get("captaincy_rating_10") is not None for c in cap_candidates) else "data_unavailable",
            },
            "lhb_rhb": lhb_rhb,
            "pace_vs_spin": {
                "pace_strong": pace_strong,
                "pace_vulnerable": pace_vuln,
                "spin_strong": spin_strong,
                "spin_vulnerable": spin_vuln,
                "players": ps_players,
            },
            "domestic_non_t20": {
                "players_with_records": len(nt_entries),
                "mixed_into_t20_score": False,
                "entries": nt_entries,
            },
            "completeness": {
                "squad_size": len(squad_raw),
                "t20_stats_pct": round(t20_ok * 100 / n_sq, 1),
                "fielding_pct": round(fld_ok * 100 / n_sq, 1),
                "nationality_pct": round(nat_ok * 100 / n_sq, 1),
                "batting_hand_pct": round(hand_ok * 100 / n_sq, 1),
                "bowling_family_pct": round(bfam_ok * 100 / n_sq, 1),
            },
            "strengths_weaknesses": sw_players,
        })

    sources = db.query(DataSource).order_by(DataSource.matches_ingested.desc()).all()
    supplementary_audit = verify_supplementary_bundle(team_insights)

    return {
        "snapshot_id": snap.id,
        "session_name": snap.session.name if snap.session else None,
        "statistical_cutoff_date": str(snap.statistical_cutoff_date) if snap.statistical_cutoff_date else None,
        "scoring_versions": SCORING_VERSIONS,
        "supplementary_verification": supplementary_audit,
        "freshness_and_reliability": {
            "primary_freshness": "static_snapshot",
            "note": "Core statistics come from the verified Cricsheet ODC-By 1.0 ball-by-ball snapshot. External live providers show explicit live/cached/unavailable states.",
            "sources": [
                {
                    "code": s.code,
                    "name": s.name,
                    "cutoff_date": str(s.statistical_cutoff_date) if s.statistical_cutoff_date else None,
                    "reliability_score": s.reliability_score,
                    "matches_ingested": s.matches_ingested,
                    "freshness_status": "static_snapshot",
                }
                for s in sources
            ],
        },
        "teams": team_insights,
    }
