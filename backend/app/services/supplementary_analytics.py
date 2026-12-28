"""
Supplementary Analytics Engine (strictly separate from the immutable IPL-SI-v1.0 100-point rubric!).

Implements:
  1. Fielding Performance Analysis (normalized per match from real Cricsheet ball-by-ball data;
     dropped_catches & catch_success_rate remain explicitly 'data_unavailable' when absent)
  2. Captaincy Skill Analysis (min sample size >= 10, win% confounding warning, separates
     statistical evidence from tactical assessment; reports 'data_unavailable' if unrecorded)
  3. Left-Hand / Right-Hand Batting Combination (evaluates alternation, consecutive same-handed
     stretches, PP/Mid/Death handedness balance — does NOT naively reward more LHBs!)
  4. Batter Pace-vs-Spin Analysis (runs, balls, SR, avg, dismissal rate, boundary% from real
     `player_matchups` joined with verified `players.bowling_family`, strict min sample >= 30 balls)
  5. Non-T20 Supporting Evidence (Ranji, VHT, U-19, India A kept STRICTLY separate from T20 scores!)
  6. Scoring Version Comparison (preserves IPL-SI-v1.0 exactly unchanged alongside optional
     supplementary visibility)
"""
from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.analytics_ext import (
    PlayerCaptaincyRecord,
    PlayerFieldingStat,
    PlayerNonT20Record,
)
from app.models.player import Player, PlayerMatchup
from app.services.data_quality import classify_missing_stat_state

MIN_FIELDING_MATCHES = 10
MIN_CAPTAINCY_MATCHES = 10
MIN_PACE_SPIN_BALLS = 30

SCORING_VERSIONS = {
    "IPL-SI-v1.0": {
        "name": "Original Fixed 100-Point Rubric (Immutable)",
        "description": "Exact 10/10/10/10/10/15/10/10/10/5 rubric preserved unchanged for full reproducibility.",
        "includes_supplementary": False,
    },
    "IPL-SI-v2.0-extended": {
        "name": "Extended Side-by-Side Comparison View",
        "description": (
            "Preserves the original IPL-SI-v1.0 score verbatim and reports fielding, captaincy, "
            "LHB/RHB balance, pace-vs-spin matchups, and non-T20 supporting evidence as separate, "
            "auditable modules whenever sufficient verified data exists."
        ),
        "includes_supplementary": True,
    },
}


def analyze_player_fielding(fielding_row: Optional[PlayerFieldingStat], player_exists: bool = True) -> dict[str, Any]:
    if not fielding_row or fielding_row.matches_fielded <= 0:
        return {
            "status": classify_missing_stat_state(player_exists, 0 if player_exists else None, None),
            "matches_fielded": 0,
            "catches": None,
            "caught_and_bowled": None,
            "run_outs_direct": None,
            "run_outs_assisted": None,
            "stumpings": None,
            "dropped_catches": None,
            "catch_success_rate": None,
            "dropped_catches_status": "data_unavailable",
            "catches_per_match": None,
            "run_outs_per_match": None,
            "stumpings_per_match": None,
            "fielding_involvement_per_match": None,
            "fielding_rating_10": None,
            "note": "Insufficient verified fielding records — not assumed average.",
        }

    m = fielding_row.matches_fielded
    tot_ro = fielding_row.run_outs_direct + fielding_row.run_outs_assisted
    tot_inv = fielding_row.catches + tot_ro + fielding_row.stumpings
    c_pm = fielding_row.catches / m
    ro_pm = tot_ro / m
    st_pm = fielding_row.stumpings / m
    inv_pm = tot_inv / m

    # Opportunity-normalized rating (separate outfield vs keeper-style credit; direct hits get slightly higher weight)
    # Calibrated around realistic T20 medians (~0.40 catches/m, ~0.06 RO/m). Only computed when m >= MIN_FIELDING_MATCHES.
    rating_10 = None
    data_status = "low_sample"
    if m >= MIN_FIELDING_MATCHES:
        raw = 5.0 + (c_pm - 0.36) * 4.5 + ((fielding_row.run_outs_direct * 1.4 + fielding_row.run_outs_assisted * 0.8) / m - 0.05) * 14.0 + st_pm * 4.0
        rating_10 = round(max(2.0, min(9.8, raw)), 2)
        data_status = "verified"

    return {
        "status": data_status,
        "matches_fielded": m,
        "catches": fielding_row.catches,
        "caught_and_bowled": fielding_row.caught_and_bowled,
        "run_outs_direct": fielding_row.run_outs_direct,
        "run_outs_assisted": fielding_row.run_outs_assisted,
        "stumpings": fielding_row.stumpings,
        "dropped_catches": fielding_row.dropped_catches,
        "catch_success_rate": fielding_row.catch_success_rate,
        "dropped_catches_status": "available" if fielding_row.dropped_catches is not None else "data_unavailable",
        "catches_per_match": round(c_pm, 3),
        "run_outs_per_match": round(ro_pm, 3),
        "stumpings_per_match": round(st_pm, 3),
        "fielding_involvement_per_match": round(inv_pm, 3),
        "fielding_rating_10": rating_10,
        "source_code": fielding_row.source_code,
        "cutoff_date": str(fielding_row.cutoff_date) if fielding_row.cutoff_date else None,
        "note": (
            f"Verified from {m} Cricsheet matches. Dropped catches & catch success % are not tracked in Cricsheet and remain NULL."
            if data_status == "verified"
            else f"Low sample ({m} < {MIN_FIELDING_MATCHES} matches); raw counts shown without rating."
        ),
    }


def analyze_player_captaincy(records: list[PlayerCaptaincyRecord], player_exists: bool = True) -> dict[str, Any]:
    if not records:
        return {
            "status": classify_missing_stat_state(player_exists, None, None),
            "matches_captained": 0,
            "win_pct": None,
            "knockout_record": None,
            "chase_record": None,
            "defend_record": None,
            "captaincy_rating_10": None,
            "evidence_type": "none",
            "tactical_assessment": None,
            "confounding_warning": "No verified captaincy match logs available (Cricsheet match JSONs do not include captaincy fields). Import via /api/insights/captaincy/import.",
        }

    m = sum(r.matches_captained for r in records)
    w = sum(r.wins for r in records)
    l = sum(r.losses for r in records)
    nr = sum(r.no_results for r in records)
    ko_m = sum(r.knockout_matches for r in records)
    ko_w = sum(r.knockout_wins for r in records)
    ch_m = sum(r.chase_matches for r in records)
    ch_w = sum(r.chase_wins for r in records)
    df_m = sum(r.defend_matches for r in records)
    df_w = sum(r.defend_wins for r in records)

    decided = w + l
    win_pct = round((w * 100.0 / decided), 1) if decided > 0 else None
    ko_pct = round((ko_w * 100.0 / ko_m), 1) if ko_m > 0 else None

    rating_10 = None
    status = "low_sample"
    if m >= MIN_CAPTAINCY_MATCHES and win_pct is not None:
        # Mildly shrunk toward 50% so small samples aren't overstated; experience bonus capped gently
        shrunk_wr = (w + 6.0 * 0.50) / (max(1, decided) + 6.0)
        exp_bonus = min(1.0, m / 60.0) * 0.8
        ko_bonus = ((ko_w / ko_m) - 0.50) * 1.2 if ko_m >= 4 else 0.0
        rating_10 = round(max(2.5, min(9.5, 5.2 + (shrunk_wr - 0.50) * 8.0 + exp_bonus + ko_bonus)), 2)
        status = "verified"

    return {
        "status": status,
        "matches_captained": m,
        "wins": w,
        "losses": l,
        "no_results": nr,
        "win_pct": win_pct,
        "knockout_record": {"matches": ko_m, "wins": ko_w, "win_pct": ko_pct} if ko_m > 0 else None,
        "chase_record": {"matches": ch_m, "wins": ch_w, "win_pct": round(ch_w * 100.0 / ch_m, 1)} if ch_m > 0 else None,
        "defend_record": {"matches": df_m, "wins": df_w, "win_pct": round(df_w * 100.0 / df_m, 1)} if df_m > 0 else None,
        "captaincy_rating_10": rating_10,
        "evidence_type": "verified_statistical_evidence",
        "tactical_notes": [r.tactical_notes for r in records if r.tactical_notes],
        "sources": sorted({r.source_code for r in records}),
        "confounding_warning": (
            "Win percentage reflects team strength as well as captaincy decisions and is NOT sole proof of individual captaincy quality. "
            "Bowling rotation, death-over calls, and Impact Player usage require separate tactical film/ball-sequence review."
        ),
    }


def analyze_lhb_rhb_combination(xi_players: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Evaluate batting-order handedness balance without naively rewarding more LHBs.
    Measures switches, max consecutive same-handed stretch (top 7), and phase balance.
    """
    if not xi_players:
        return {"status": "no_recorded_matches", "combo_score_10": None, "coverage_pct": 0.0}

    def _hand(p: dict[str, Any]) -> Optional[str]:
        h = (p.get("batting_hand") or "").upper()
        if h.startswith("L"):
            return "LHB"
        if h.startswith("R"):
            return "RHB"
        return None

    top7 = xi_players[:7]
    all_hands = [_hand(p) for p in xi_players]
    top7_hands = [_hand(p) for p in top7]
    known_top7 = [h for h in top7_hands if h is not None]
    coverage_pct = round(len(known_top7) * 100.0 / max(1, len(top7)), 1)

    if len(known_top7) < 5:
        return {
            "status": "data_unavailable",
            "coverage_pct": coverage_pct,
            "known_top7": len(known_top7),
            "lhb_count_xi": sum(1 for h in all_hands if h == "LHB"),
            "rhb_count_xi": sum(1 for h in all_hands if h == "RHB"),
            "unknown_count_xi": sum(1 for h in all_hands if h is None),
            "combo_score_10": None,
            "note": (
                f"Batting hand verified for only {len(known_top7)}/{len(top7)} top-7 batters. "
                "Import verified batting_hand metadata via /api/insights/player-metadata/import to compute LHB/RHB combo score."
            ),
        }

    def _phase_dist(slice_p: list[dict[str, Any]]) -> dict[str, int]:
        hs = [_hand(p) for p in slice_p]
        return {
            "LHB": sum(1 for h in hs if h == "LHB"),
            "RHB": sum(1 for h in hs if h == "RHB"),
            "UNKNOWN": sum(1 for h in hs if h is None),
        }

    # Count switches and max consecutive same-hand streak across known top-7 batters
    switches = 0
    max_streak = 1
    cur_streak = 1
    for i in range(1, len(known_top7)):
        if known_top7[i] != known_top7[i - 1]:
            switches += 1
            cur_streak = 1
        else:
            cur_streak += 1
            max_streak = max(max_streak, cur_streak)

    lhb_top7 = sum(1 for h in known_top7 if h == "LHB")
    rhb_top7 = sum(1 for h in known_top7 if h == "RHB")
    lhb_share = lhb_top7 / len(known_top7)

    # Balanced optimum around 35%-65% LHB share (does NOT reward 7 LHBs over 4 RHB + 3 LHB!)
    balance_term = max(0.0, 1.0 - abs(lhb_share - 0.45) / 0.50)
    switch_term = min(1.0, switches / max(1, len(known_top7) - 2))
    streak_penalty = max(0.0, (max_streak - 2) * 0.14)
    score_10 = round(max(2.0, min(9.8, 3.0 + (0.48 * balance_term + 0.52 * switch_term - streak_penalty) * 6.8)), 2)

    return {
        "status": "verified",
        "coverage_pct": coverage_pct,
        "lhb_count_xi": sum(1 for h in all_hands if h == "LHB"),
        "rhb_count_xi": sum(1 for h in all_hands if h == "RHB"),
        "unknown_count_xi": sum(1 for h in all_hands if h is None),
        "lhb_count_top7": lhb_top7,
        "rhb_count_top7": rhb_top7,
        "switches_top7": switches,
        "max_consecutive_same_hand_top7": max_streak,
        "phases": {
            "powerplay_1_3": _phase_dist(xi_players[:3]),
            "middle_4_6": _phase_dist(xi_players[3:6]),
            "death_5_8": _phase_dist(xi_players[4:8]),
        },
        "combo_score_10": score_10,
        "assessment": (
            "Strong LHB/RHB disruption across batting phases."
            if score_10 >= 7.5
            else ("Moderate handedness variety." if score_10 >= 5.5 else "Same-handed concentration allows opposition bowlers to settle.")
        ),
    }


def _summarize_split(runs: int, balls: int, dismissals: int, fours: int, sixes: int) -> dict[str, Any]:
    if balls < MIN_PACE_SPIN_BALLS:
        return {
            "status": "insufficient_sample" if balls > 0 else "data_unavailable",
            "balls": balls,
            "runs": runs if balls > 0 else None,
            "dismissals": dismissals if balls > 0 else None,
            "sr": round(runs * 100.0 / balls, 1) if balls > 0 else None,
            "avg": round(runs / dismissals, 2) if dismissals > 0 else None,
            "dismissal_rate_pct": round(dismissals * 100.0 / balls, 2) if balls > 0 else None,
            "boundary_pct": round((fours + sixes) * 100.0 / balls, 1) if balls > 0 else None,
            "label": "insufficient_sample",
        }
    sr = runs * 100.0 / balls
    avg = (runs / dismissals) if dismissals > 0 else None
    dis_rate = dismissals * 100.0 / balls
    bnd_pct = (fours + sixes) * 100.0 / balls
    if sr >= 142.0 and (avg is None or avg >= 26.0):
        label = "strong"
    elif sr < 118.0 or (avg is not None and avg < 18.0 and dis_rate > 6.5):
        label = "vulnerable"
    else:
        label = "neutral"
    return {
        "status": "verified",
        "balls": balls,
        "runs": runs,
        "dismissals": dismissals,
        "sr": round(sr, 1),
        "avg": round(avg, 2) if avg is not None else None,
        "dismissal_rate_pct": round(dis_rate, 2),
        "boundary_pct": round(bnd_pct, 1),
        "label": label,
    }


def analyze_player_pace_spin(db: Session, player_id: int) -> dict[str, Any]:
    """
    Aggregate real `player_matchups` rows (36k+ Cricsheet pairs) grouped by
    verified `players.bowling_family` ('pace' vs 'spin').
    Never fabricates labels when bowling_family is unenriched or sample < 30 balls!
    """
    rows = (
        db.query(PlayerMatchup, Player.bowling_family)
        .join(Player, Player.id == PlayerMatchup.bowler_id)
        .filter(PlayerMatchup.batter_id == player_id)
        .all()
    )
    if not rows:
        return {
            "status": "no_recorded_matches",
            "vs_pace": _summarize_split(0, 0, 0, 0, 0),
            "vs_spin": _summarize_split(0, 0, 0, 0, 0),
            "unclassified_balls": 0,
            "total_matchup_balls": 0,
            "note": "No ball-by-ball batter-vs-bowler matchup rows recorded.",
        }

    buckets = {"pace": [0, 0, 0, 0, 0], "spin": [0, 0, 0, 0, 0]}
    unclassified_balls = 0
    total_balls = 0
    for m, bfam in rows:
        b = int(m.balls or 0)
        total_balls += b
        fam = (bfam or "").lower()
        if fam in ("pace", "spin"):
            buckets[fam][0] += int(m.runs or 0)
            buckets[fam][1] += b
            buckets[fam][2] += int(m.dismissals or 0)
            buckets[fam][3] += int(m.fours or 0)
            buckets[fam][4] += int(m.sixes or 0)
        else:
            unclassified_balls += b

    vp = _summarize_split(*buckets["pace"])
    vs = _summarize_split(*buckets["spin"])
    overall_status = (
        "verified"
        if (vp["status"] == "verified" or vs["status"] == "verified")
        else ("data_unavailable" if unclassified_balls > 0 else "insufficient_sample")
    )
    return {
        "status": overall_status,
        "vs_pace": vp,
        "vs_spin": vs,
        "unclassified_balls": unclassified_balls,
        "total_matchup_balls": total_balls,
        "note": (
            f"{unclassified_balls}/{total_balls} balls faced against bowlers without verified bowling_family metadata. Import verified bowling_family via /api/insights/player-metadata/import."
            if unclassified_balls > 0 and overall_status != "verified"
            else f"Derived from {total_balls} real Cricsheet matchup balls (min {MIN_PACE_SPIN_BALLS} balls per split for strength/weakness tags)."
        ),
    }


def analyze_non_t20_evidence(records: list[PlayerNonT20Record]) -> dict[str, Any]:
    """Summarize non-T20 records STRICTLY as supplementary development evidence (never mixed into T20 ratings!)."""
    if not records:
        return {
            "status": "data_unavailable",
            "records_count": 0,
            "formats": [],
            "used_in_t20_rating": False,
            "note": "No Ranji / Vijay Hazare / U-19 / India A records imported yet. Non-T20 formats never substitute directly for T20 scores.",
        }
    return {
        "status": "verified",
        "records_count": len(records),
        "used_in_t20_rating": False,
        "formats": sorted({r.format_type for r in records}),
        "entries": [
            {
                "format_type": r.format_type,
                "competition_name": r.competition_name,
                "season": r.season,
                "matches": r.matches,
                "innings": r.innings,
                "runs": r.runs,
                "bat_avg": r.bat_avg,
                "bat_sr": r.bat_sr,
                "fifties": r.fifties,
                "hundreds": r.hundreds,
                "wickets": r.wickets,
                "bowl_avg": r.bowl_avg,
                "bowl_econ": r.bowl_econ,
                "source_code": r.source_code,
                "source_url": r.source_url,
            }
            for r in records
        ],
        "note": "Supplementary evidence only (technique, consistency, development). Excluded from T20 35/25/20/10/10 and 100-pt formulas.",
    }
