import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AuctionSession,
    DataSource,
    EvaluationAuditLog,
    EvaluationSnapshot,
    Player,
    PlayerCompetitionStat,
    SquadMember,
    TeamEvaluation,
)
from app.services.ai_explainer import generate_evaluation_summary
from app.services.matchup_engine import build_all_team_matchups
from app.services.pitch_intelligence import evaluate_team_pitches
from app.services.simulator import simulate_tournament, simulate_tournament_v2
from app.services.team_scoring_engine import evaluate_team_from_xi
from app.services.team_scoring_v2 import evaluate_team_v2
from app.services.verification_engine import run_independent_verification, verify_v2_evaluation
from app.services.xi_optimizer import generate_all_tactical_xis


def _phase_score(runs: int, balls: int, wkts: int, bench_econ: float, comp_base: float = 5.5) -> float:
    if balls < 18:
        return round(comp_base, 3)
    econ = runs * 6.0 / balls
    w_rate = wkts * 24.0 / balls  # wkts per 4 overs
    shrunk_econ = (balls * econ + 48.0 * bench_econ) / (balls + 48.0)
    raw = 6.0 + (bench_econ - shrunk_econ) * 0.95 + (w_rate - 1.1) * 0.85
    return round(max(2.0, min(9.8, raw)), 3)


def _build_player_eval_dict(
    p: Player,
    sm: SquadMember,
    career: PlayerCompetitionStat | None,
    ipl3: PlayerCompetitionStat | None,
) -> dict[str, Any]:
    # Prefer recent 3-year IPL where available, blend smoothly with career T20 for phase ratings
    src = ipl3 if (ipl3 and (ipl3.balls_bowled or 0) >= 60) else career
    pp_score = _phase_score(src.pp_bowl_runs, src.pp_bowl_balls, src.pp_bowl_wkts, 7.8) if src else 5.0
    mid_score = _phase_score(src.mid_bowl_runs, src.mid_bowl_balls, src.mid_bowl_wkts, 7.6) if src else 5.0
    death_score = _phase_score(src.death_bowl_runs, src.death_bowl_balls, src.death_bowl_wkts, 9.7) if src else 4.8

    fin_raw = (src.finishing_index if src and src.finishing_index is not None else (career.finishing_index if career else None))
    fin_score = round(2.2 + (fin_raw / 100.0) * 7.5, 3) if fin_raw is not None else float(p.batting_rating or p.overall_rating or 5.0)

    chase_sr = (career.chase_runs * 100.0 / career.chase_balls) if (career and career.chase_balls >= 40) else None
    chase_score = round(max(2.5, min(9.6, 5.8 + ((chase_sr - 130.0) * 0.05))), 3) if chase_sr else float(p.batting_rating or p.overall_rating or 5.0)

    return {
        "id": p.id,
        "cricsheet_id": p.cricsheet_id,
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
        "bowling_style": p.bowling_style,
        "bowling_family": p.bowling_family,
        "is_wicketkeeper": bool(sm.is_wicketkeeper_override if sm.is_wicketkeeper_override is not None else p.is_wicketkeeper),
        "is_captain": sm.is_captain,
        "is_available": bool(sm.is_available and p.availability_status != "unavailable"),
        "price_crore": sm.price_crore,
        "acquisition_type": sm.acquisition_type,
        "overall_rating": float(p.overall_rating or 5.0),
        "proven_rating": float(p.proven_rating or 5.0),
        "potential_rating": float(p.potential_rating or 5.0),
        "batting_rating": float(p.batting_rating) if p.batting_rating is not None else None,
        "bowling_rating": float(p.bowling_rating) if p.bowling_rating is not None else None,
        "recent_form_rating": float(p.recent_form_rating or p.overall_rating or 5.0),
        "data_confidence": 0.0 if p.data_confidence is None else float(p.data_confidence),
        "total_t20_matches": p.total_t20_matches,
        "total_ipl_matches": p.total_ipl_matches,
        "career_balls_bowled": career.balls_bowled if career else 0,
        "career_bat_sr": career.bat_sr if career else None,
        "career_bat_avg": career.bat_avg if career else None,
        "career_bowl_econ": career.bowl_econ if career else None,
        "career_wickets": career.wickets if career else 0,
        "career_runs": career.runs if career else 0,
        "death_bowl_balls": src.death_bowl_balls if src else 0,
        "pp_bowl_score": pp_score,
        "mid_bowl_score": mid_score,
        "death_bowl_score": death_score,
        "finishing_score": fin_score,
        "chase_bat_score": chase_score,
    }


def finalize_and_evaluate_session(
    db: Session,
    session_id: int,
    iterations: int = 10000,
    evaluation_mode: str = "all_teams",
    methodology_version: str = "IPL-SI-v2.0",
    xi_mode: str = "optimized",
) -> EvaluationSnapshot:
    """
    Freeze squads, rules, and statistical cutoff; optimize all 7 tactical Playing XIs per team
    using Google OR-Tools; evaluate on fixed 100-pt rubric; score 10 pitch conditions; run
    Monte Carlo simulations; execute independent verification & tie-breakers; persist snapshot.

    evaluation_mode:
      - "all_teams" (default): Evaluates and simulates EVERY evaluable squad using a clearly
        flagged provisional best-available XI when strict IPL legality cannot be achieved.
      - "strict_ipl": Excludes non-compliant squads from strict standings and tournament odds.
    """
    settings = get_settings()
    sess = db.get(AuctionSession, session_id)
    if sess is None:
        raise ValueError(f"Auction session {session_id} not found")
    if len(sess.teams) < 1:
        raise ValueError("Cannot evaluate an auction session with zero teams")

    eff_mode = "strict_ipl" if evaluation_mode == "strict_ipl" else "all_teams"
    strict_mode = (eff_mode == "strict_ipl")
    eff_xi_mode = "submitted" if xi_mode == "submitted" else "optimized"
    use_v2 = (methodology_version != "IPL-SI-v1.0")
    eff_version = "IPL-SI-v2.0" if use_v2 else "IPL-SI-v1.0"

    rules = {
        "overseas_xi_limit": settings.default_overseas_xi_limit,
        "overseas_squad_limit": settings.default_overseas_squad_limit,
        "min_squad_size": settings.default_min_squad_size,
        "max_squad_size": settings.default_max_squad_size,
        "min_bowling_options": settings.default_min_bowling_options,
        "require_wicketkeeper": True,
        "evaluation_mode": eff_mode,
        "xi_mode": eff_xi_mode,
        "methodology_version": eff_version,
        **(sess.rules or {}),
    }
    rules["evaluation_mode"] = eff_mode
    rules["xi_mode"] = eff_xi_mode
    rules["methodology_version"] = eff_version

    # Latest statistical cutoff from data sources
    latest_src = db.query(DataSource).order_by(DataSource.statistical_cutoff_date.desc()).first()
    cutoff_date = latest_src.statistical_cutoff_date if latest_src else None

    # Preload all players & stats needed
    all_pids = {sm.player_id for t in sess.teams for sm in t.squad_members}
    players = {p.id: p for p in db.query(Player).filter(Player.id.in_(all_pids)).all()}
    stats = (
        db.query(PlayerCompetitionStat)
        .filter(
            PlayerCompetitionStat.player_id.in_(all_pids),
            PlayerCompetitionStat.window_type.in_(["career_t20", "ipl_last3"]),
        )
        .all()
    )
    stat_map: dict[tuple[int, str], PlayerCompetitionStat] = {(s.player_id, s.window_type): s for s in stats}

    # Compute deterministic frozen squad hash (order-invariant across teams & players!)
    hash_payload = sorted(
        (t.id, sorted(sm.player_id for sm in t.squad_members))
        for t in sess.teams
    )
    squad_hash = hashlib.sha256(json.dumps(hash_payload).encode("utf-8")).hexdigest()[:24]

    team_results: list[dict[str, Any]] = []
    for team in sess.teams:
        squad_dicts = []
        for sm in team.squad_members:
            p = players.get(sm.player_id)
            if p is None:
                continue
            squad_dicts.append(_build_player_eval_dict(
                p, sm,
                stat_map.get((p.id, "career_t20")),
                stat_map.get((p.id, "ipl_last3")),
            ))
        playing_xis = generate_all_tactical_xis(squad_dicts, rules=rules, strict_mode=strict_mode)
        active_xi = playing_xis["submitted"] if eff_xi_mode == "submitted" else playing_xis["balanced"]
        scored_v1 = evaluate_team_from_xi(active_xi, squad_dicts)
        scored_v2 = evaluate_team_v2(active_xi, squad_dicts)
        scored = scored_v2 if use_v2 else scored_v1
        pitch_ratings = evaluate_team_pitches(scored["category_scores"], playing_xis)

        tactical = dict(scored["tactical_summary"])
        tactical["v1_score"] = round(scored_v1["total_score"], 2)
        tactical["v2_score"] = round(scored_v2["total_score"], 2)
        tactical["score_delta_v2_minus_v1"] = round(scored_v2["total_score"] - scored_v1["total_score"], 2)
        tactical["xi_mode"] = eff_xi_mode
        tactical["bowling_plan"] = scored_v2.get("bowling_plan")

        team_results.append({
            "team_id": team.id,
            "team_name": team.name,
            "team_code": team.short_code,
            "total_score": scored["total_score"],
            "confidence_score": scored["confidence_score"],
            "is_legal_xi": scored["is_legal_xi"],
            "category_scores": scored["category_scores"],
            "playing_xis": playing_xis,
            "pitch_ratings": pitch_ratings,
            "tactical_summary": tactical,
            "frozen_squad_players": squad_dicts,
            "bowling_plan": scored_v2.get("bowling_plan"),
        })

    # Independent verification & tie-breaker audit (V2-aware)
    if use_v2:
        verification = verify_v2_evaluation(team_results, rules)
    else:
        verification = run_independent_verification(team_results, rules)

    # Sort deterministically by fixed 100-pt score, then tie-breakers if exact tie
    def _rank_key(t: dict[str, Any]):
        cs = t["category_scores"]
        pitch_avg = sum(c["score_10"] for c in t["pitch_ratings"].values()) / max(1, len(t["pitch_ratings"]))
        return (
            -round(t["total_score"], 6),
            -round(cs["death_bowling"]["score"], 6),
            -round(cs["team_balance_flexibility"]["score"], 6),
            -round(cs["recent_t20_form"]["score"], 6),
            -round(cs["middle_overs_bowling"]["score"], 6),
            -round(pitch_avg, 6),
            t["team_code"],
        )

    team_results.sort(key=_rank_key)
    for idx, tr in enumerate(team_results, start=1):
        tr["rank"] = idx

    # Build condition-specific cross-team rankings
    pitch_rankings: dict[str, list[dict[str, Any]]] = {}
    if team_results:
        for cond_code in team_results[0]["pitch_ratings"]:
            ranked_c = sorted(
                team_results,
                key=lambda t: (-t["pitch_ratings"][cond_code]["score_10"], -t["total_score"]),
            )
            pitch_rankings[cond_code] = [
                {
                    "rank": r,
                    "team_id": t["team_id"],
                    "team_name": t["team_name"],
                    "team_code": t["team_code"],
                    "score_10": t["pitch_ratings"][cond_code]["score_10"],
                    "recommended_xi_mode": t["pitch_ratings"][cond_code]["recommended_xi_mode"],
                    "advantages": t["pitch_ratings"][cond_code]["advantages"],
                    "disadvantages": t["pitch_ratings"][cond_code]["disadvantages"],
                }
                for r, t in enumerate(ranked_c, start=1)
            ]

    # Matchup intelligence (all pairs + #1 vs #2 breakdown using real Cricsheet H2H!)
    matchups_bundle = build_all_team_matchups(team_results, db=db)
    for tr in team_results:
        ms = matchups_bundle["team_summaries"].get(str(tr["team_id"]))
        if ms:
            tr["tactical_summary"]["best_matchup"] = ms.get("best_matchup")
            tr["tactical_summary"]["worst_matchup"] = ms.get("worst_matchup")

    # Monte Carlo tournament simulation (V2 calibrated matchup model, default 10,000 runs):
    if strict_mode:
        sim_teams = [t for t in team_results if t["is_legal_xi"]]
    else:
        sim_teams = [
            t for t in team_results
            if t["total_score"] > 0 and t["tactical_summary"].get("compliance_status") != "insufficient_data"
        ]
    sim_res = None
    if len(sim_teams) >= 2:
        if use_v2:
            sim_res = simulate_tournament_v2(
                [
                    {
                        "team_id": t["team_id"],
                        "team_name": t["team_name"],
                        "team_code": t["team_code"],
                        "score": t["total_score"],
                        "confidence_score": t["confidence_score"],
                        "category_scores": t["category_scores"],
                        "is_legal_xi": t["is_legal_xi"],
                        "compliance_status": t["tactical_summary"].get("compliance_status", "strict_legal"),
                    }
                    for t in sim_teams
                ],
                iterations=iterations,
            )
            sim_res["matchups_top2"] = matchups_bundle["top2_head_to_head"]
        else:
            sim_res = simulate_tournament(
                [
                    {
                        "team_id": t["team_id"],
                        "team_name": t["team_name"],
                        "team_code": t["team_code"],
                        "score": t["total_score"],
                        "is_legal_xi": t["is_legal_xi"],
                        "compliance_status": t["tactical_summary"].get("compliance_status", "strict_legal"),
                    }
                    for t in sim_teams
                ],
                iterations=iterations,
            )

    winner = team_results[0]
    runner_up = team_results[1] if len(team_results) > 1 else None
    ai_summary = generate_evaluation_summary(winner, runner_up, verification, sim_res, str(cutoff_date) if cutoff_date else None)

    now = datetime.now(timezone.utc)
    sess.status = "evaluated"
    sess.finalized_at = now
    sess.statistical_cutoff_date = cutoff_date
    for t in sess.teams:
        t.is_submitted = True

    snap = EvaluationSnapshot(
        session_id=sess.id,
        methodology_version=eff_version,
        data_version=f"cricsheet-{cutoff_date or 'latest'}",
        model_version="OR-Tools-CP-SAT+BP20+MC-Matchup-V2.0" if use_v2 else "OR-Tools-CP-SAT+MC-v1.0",
        statistical_cutoff_date=cutoff_date,
        frozen_rules=rules,
        frozen_squad_hash=squad_hash,
        winner_team_id=winner["team_id"],
        runner_up_team_id=runner_up["team_id"] if runner_up else None,
        close_margin_triggered=verification["close_margin_triggered"],
        tie_breaker_used=verification["tie_breaker_used"],
        verification_report=verification,
        simulation_results=sim_res,
        pitch_rankings=pitch_rankings,
        ai_summary=ai_summary,
    )
    db.add(snap)
    db.flush()

    for tr in team_results:
        db.add(TeamEvaluation(
            snapshot_id=snap.id,
            team_id=tr["team_id"],
            team_name=tr["team_name"],
            team_code=tr["team_code"],
            rank=tr["rank"],
            total_score=tr["total_score"],
            confidence_score=tr["confidence_score"],
            is_legal_xi=tr["is_legal_xi"],
            category_scores=tr["category_scores"],
            playing_xis=tr["playing_xis"],
            pitch_ratings=tr["pitch_ratings"],
            tactical_summary=tr["tactical_summary"],
            frozen_squad_players=tr["frozen_squad_players"],
        ))

    db.add(EvaluationAuditLog(
        session_id=sess.id,
        action="finalize_and_evaluate",
        actor="evaluation_orchestrator",
        details={
            "snapshot_id": snap.id,
            "squad_hash": squad_hash,
            "winner": winner["team_name"],
            "winner_score": winner["total_score"],
            "verification_status": verification["overall_status"],
        },
    ))
    db.commit()
    db.refresh(snap)
    return snap
