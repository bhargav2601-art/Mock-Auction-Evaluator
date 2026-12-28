import math
import logging
from datetime import date, timedelta
from typing import Any, Optional

import numpy as np
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Competition, Player, PlayerCompetitionStat, PlayerMatchPerformance

logger = logging.getLogger(__name__)

# Role-specific baseline benchmarks (derived dynamically from corpus when available, with sane T20 priors)
DEFAULT_BENCHMARKS = {
    "opener": {"bat_avg": 27.0, "bat_sr": 132.0, "bnd_pct": 18.0, "dot_pct": 38.0},
    "top_order": {"bat_avg": 28.0, "bat_sr": 130.0, "bnd_pct": 17.0, "dot_pct": 37.0},
    "middle_order": {"bat_avg": 25.0, "bat_sr": 132.0, "bnd_pct": 16.5, "dot_pct": 35.0},
    "finisher": {"bat_avg": 21.0, "bat_sr": 146.0, "bnd_pct": 20.0, "dot_pct": 33.0},
    "lower_order": {"bat_avg": 13.0, "bat_sr": 115.0, "bnd_pct": 13.0, "dot_pct": 42.0},
    "overall_bat": {"bat_avg": 24.0, "bat_sr": 130.0},
    "overall_bowl": {"econ": 8.10, "sr": 20.0, "avg": 27.0, "dot_pct": 36.0},
    "pp_bowl": {"econ": 7.75, "sr": 22.0, "dot_pct": 43.0},
    "mid_bowl": {"econ": 7.55, "sr": 20.5, "dot_pct": 35.0},
    "death_bowl": {"econ": 9.65, "sr": 14.5, "dot_pct": 28.0},
}

# Fixed mandatory window weights (Section 9)
FIXED_WEIGHTS = {
    "recent_12m": 0.35,
    "ipl_last3": 0.25,
    "other_t20": 0.20,
    "career_t20": 0.10,
    "international_t20": 0.10,
}

# Overlap documentation (explicit transparency against double-counting)
WINDOW_OVERLAP_NOTES = (
    "Overlap disclosure: 'recent_12m' may include matches from the latest completed IPL season, "
    "recent T20Is, and other T20 leagues; 'career_t20' aggregates all standard T20 competitions "
    "across the player's ingested history. This fixed 35/25/20/10/10 weighting is mandated by "
    "methodology IPL-SI-v1.0 to prioritize recency and IPL relevance while preserving career context. "
    "Effective marginal shares are computed and exposed per player so analysts can inspect overlap."
)


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def _shrink(val: Optional[float], n: float, prior: float, k: float) -> float:
    """Empirical Bayes shrinkage toward role/corpus prior to eliminate small-sample noise."""
    if val is None or n <= 0:
        return prior
    return (n * val + k * prior) / (n + k)


def _safe_rate(num: float, den: float, mult: float = 1.0) -> Optional[float]:
    return (num * mult) / den if den > 0 else None


def classify_role(career: Optional[PlayerCompetitionStat], is_wk: bool) -> tuple[str, Optional[str], Optional[str]]:
    """
    Objective role classification purely from verified match workload.
    Returns (primary_role, secondary_role, batting_band).
    """
    if career is None:
        return ("Wicketkeeper-Batter" if is_wk else "Unknown"), None, None

    matches = max(1, career.matches)
    balls_f = career.balls_faced or 0
    balls_b = career.balls_bowled or 0
    avg_pos = career.avg_bat_position

    # Determine batting band
    band = None
    if balls_f >= 20 and avg_pos is not None:
        if avg_pos <= 2.3:
            band = "opener"
        elif avg_pos <= 3.6:
            band = "top_order"
        elif avg_pos <= 5.4:
            band = "middle_order"
        elif avg_pos <= 7.2:
            band = "finisher"
        else:
            band = "lower_order"

    balls_per_match_bat = balls_f / matches
    balls_per_match_bowl = balls_b / matches
    # Strictly workload-rate based so 250-match veterans (e.g. Bumrah batting / Kohli bowling)
    # are NEVER misclassified as All-Rounders due to cumulative career balls, while real
    # batting all-rounders (e.g. Stoinis 9.5/m, Jacks 8.3/m, Dube 6.0/m) are recognized!
    is_regular_batter = (balls_per_match_bat >= 9.0 and balls_f >= 50)
    is_regular_bowler = (balls_per_match_bowl >= 9.0 and balls_b >= 60)
    is_part_time_bowler = (balls_per_match_bowl >= 4.5 and balls_b >= 60)

    # Check death/pp share for secondary role
    death_share = (career.death_bowl_balls / balls_b) if balls_b > 0 else 0.0
    pp_share = (career.pp_bowl_balls / balls_b) if balls_b > 0 else 0.0

    secondary = None
    if is_wk:
        primary = "Wicketkeeper-Batter"
        if band == "finisher":
            secondary = "Finisher"
        elif band == "opener":
            secondary = "Opener"
    elif is_regular_batter and is_regular_bowler:
        primary = "All-Rounder"
        if death_share >= 0.30:
            secondary = "Death Bowler"
        elif band == "finisher":
            secondary = "Finisher"
        elif band == "opener":
            secondary = "Opener"
    elif is_regular_bowler and not is_regular_batter:
        primary = "Bowler"
        if death_share >= 0.30:
            secondary = "Death Bowler"
        elif pp_share >= 0.38:
            secondary = "Powerplay Bowler"
        else:
            secondary = "Middle-Overs Bowler"
    elif is_regular_batter:
        if band == "finisher":
            primary = "Finisher" if not is_part_time_bowler else "Batting All-Rounder"
        else:
            primary = "Batter"
        if is_part_time_bowler:
            secondary = "Part-Time Bowler"
        elif band == "opener":
            secondary = "Opener"
        elif band == "finisher":
            secondary = "Finisher"
    elif balls_b > balls_f:
        primary = "Bowler"
        secondary = "Emerging"
    elif balls_f > 0:
        primary = "Batter"
        secondary = "Emerging"
    else:
        primary = "Unknown"

    return primary, secondary, band


def compute_window_batting_score(
    st: PlayerCompetitionStat,
    band: str,
    bench: dict[str, dict[str, float]],
    comp_strength: float = 1.0,
) -> tuple[Optional[float], dict[str, Any]]:
    """
    Compute role-normalized batting impact score (0..100) and expected runs above benchmark.
    Returns (score_or_none, details).
    """
    bf = st.balls_faced or 0
    if bf < 12:
        return None, {}

    b = bench.get(band or "middle_order", DEFAULT_BENCHMARKS["middle_order"])
    # Role-specific weights for avg vs SR vs boundary vs dots
    if band == "finisher":
        w_avg, w_sr, w_bnd, w_dot, w_phase = 0.16, 0.38, 0.16, 0.10, 0.20
    elif band == "opener":
        w_avg, w_sr, w_bnd, w_dot, w_phase = 0.24, 0.30, 0.18, 0.12, 0.16
    elif band == "top_order":
        w_avg, w_sr, w_bnd, w_dot, w_phase = 0.30, 0.28, 0.14, 0.12, 0.16
    elif band == "lower_order":
        w_avg, w_sr, w_bnd, w_dot, w_phase = 0.15, 0.45, 0.20, 0.10, 0.10
    else:
        w_avg, w_sr, w_bnd, w_dot, w_phase = 0.26, 0.30, 0.14, 0.12, 0.18

    sr_shrunk = _shrink(st.bat_sr, bf, b["bat_sr"], 80.0)
    avg_shrunk = _shrink(st.bat_avg, max(1, st.dismissals + st.not_outs * 0.35), b["bat_avg"], 10.0)
    bnd_shrunk = _shrink(st.boundary_pct, bf, b["bnd_pct"], 80.0)
    dot_shrunk = _shrink(st.bat_dot_pct, bf, b["dot_pct"], 80.0)

    # Convert to centered 0..100 indices (50 = role benchmark)
    sr_idx = _clamp(50.0 + (sr_shrunk - b["bat_sr"]) * 1.15)
    avg_idx = _clamp(50.0 + (avg_shrunk - b["bat_avg"]) * 1.85)
    bnd_idx = _clamp(50.0 + (bnd_shrunk - b["bnd_pct"]) * 3.0)
    # Only use dot_pct when dot balls were actually recorded (e.g. non-zero or career/comp window)
    has_bat_dot_data = (st.bat_dots or 0) > 0
    dot_idx = _clamp(50.0 + (b["dot_pct"] - dot_shrunk) * 2.5) if has_bat_dot_data else (0.55 * sr_idx + 0.45 * bnd_idx)

    # Phase bonus (context-specific SR relative to phase expectation)
    phase_sr_diff = []
    if st.pp_balls >= 20:
        phase_sr_diff.append((st.pp_runs * 100.0 / st.pp_balls) - 126.0)
    if st.mid_balls >= 20:
        phase_sr_diff.append((st.mid_runs * 100.0 / st.mid_balls) - 128.0)
    if st.death_balls >= 15:
        phase_sr_diff.append((st.death_runs * 100.0 / st.death_balls) - 160.0)
    phase_idx = _clamp(50.0 + (float(np.mean(phase_sr_diff)) * 0.9 if phase_sr_diff else 0.0))

    raw = w_avg * avg_idx + w_sr * sr_idx + w_bnd * bnd_idx + w_dot * dot_idx + w_phase * phase_idx
    # Competition strength adjustment around benchmark 50
    adj = 50.0 + (raw - 50.0) * comp_strength + (comp_strength - 0.88) * 32.0
    adj = _clamp(adj)

    # Expected runs above benchmark (per 100 balls faced, adjusted by competition strength)
    exp_runs_above = round(((sr_shrunk - b["bat_sr"]) / 100.0) * bf * comp_strength, 2)

    # Finishing index (0..100)
    fin_idx = None
    if st.death_balls >= 18:
        dsr = st.death_runs * 100.0 / st.death_balls
        fin_shrunk = _shrink(dsr, st.death_balls, 155.0, 45.0)
        fin_idx = round(_clamp(50.0 + (fin_shrunk - 155.0) * 1.15), 2)

    return round(adj, 2), {
        "exp_runs_above_bench": exp_runs_above,
        "finishing_index": fin_idx,
        "sr_idx": round(sr_idx, 1),
        "avg_idx": round(avg_idx, 1),
    }


def compute_window_bowling_score(
    st: PlayerCompetitionStat,
    bench: dict[str, dict[str, float]],
    comp_strength: float = 1.0,
) -> tuple[Optional[float], dict[str, Any]]:
    """
    Compute phase-weighted bowling impact score (0..100) and runs prevented relative to benchmark.
    Rewards difficult roles (especially death bowling) rather than raw wickets alone.
    """
    bb = st.balls_bowled or 0
    if bb < 18:
        return None, {}

    ob = bench["overall_bowl"]
    econ_s = _shrink(st.bowl_econ, bb, ob["econ"], 96.0)
    sr_s = _shrink(st.bowl_sr, max(1, st.wickets), ob["sr"], 6.0)
    dot_s = _shrink(st.bowl_dot_pct, bb, ob["dot_pct"], 96.0)

    # Phase-expected economy (so death bowlers aren't punished vs middle-overs spinners)
    exp_runs = 0.0
    if st.pp_bowl_balls > 0:
        exp_runs += (st.pp_bowl_balls / 6.0) * bench["pp_bowl"]["econ"]
    if st.mid_bowl_balls > 0:
        exp_runs += (st.mid_bowl_balls / 6.0) * bench["mid_bowl"]["econ"]
    if st.death_bowl_balls > 0:
        exp_runs += (st.death_bowl_balls / 6.0) * bench["death_bowl"]["econ"]
    if exp_runs <= 0:
        exp_runs = (bb / 6.0) * ob["econ"]

    runs_prevented = round((exp_runs - st.runs_conceded) * comp_strength, 2)
    rp_per_over = runs_prevented / max(1.0, bb / 6.0)

    # Indices (50 = benchmark) — scaled so elite T20 bowlers (~6.8 econ, ~14 SR) reach 8.0-9.2/10
    rp_idx = _clamp(50.0 + rp_per_over * 22.0)
    wkt_idx = _clamp(50.0 + (ob["sr"] - sr_s) * 3.4)
    has_dot_data = (st.bowl_dots or 0) > 0
    dot_idx = _clamp(50.0 + (dot_s - ob["dot_pct"]) * 2.2) if has_dot_data else rp_idx

    # Death bowling bonus index
    death_share = st.death_bowl_balls / bb if bb > 0 else 0.0
    death_bonus = 0.0
    if st.death_bowl_balls >= 24:
        d_econ = st.death_bowl_runs * 6.0 / st.death_bowl_balls
        d_diff = bench["death_bowl"]["econ"] - _shrink(d_econ, st.death_bowl_balls, bench["death_bowl"]["econ"], 48.0)
        death_bonus = _clamp(d_diff * 4.0 * min(1.0, death_share * 2.5), -6.0, 12.0)

    raw = 0.44 * rp_idx + 0.36 * wkt_idx + 0.20 * dot_idx + death_bonus
    adj = 50.0 + (raw - 50.0) * comp_strength + (comp_strength - 0.88) * 38.0
    adj = _clamp(adj)

    return round(adj, 2), {
        "runs_prevented": runs_prevented,
        "rp_per_over": round(rp_per_over, 3),
        "rp_idx": round(rp_idx, 1),
        "wkt_idx": round(wkt_idx, 1),
        "dot_idx": round(dot_idx, 1),
    }


def _combine_bat_bowl(
    primary_role: str,
    bat_score: Optional[float],
    bowl_score: Optional[float],
    bat_balls: int,
    bowl_balls: int,
) -> Optional[float]:
    if bat_score is None and bowl_score is None:
        return None
    if bat_score is None:
        return bowl_score
    if bowl_score is None:
        return bat_score
    if primary_role == "All-Rounder":
        # Genuine all-rounder synergy bonus up to +5 points on 0..100 scale
        synergy = min(6.0, (min(bat_score, bowl_score) / 100.0) * 6.5)
        return round(_clamp(0.54 * bat_score + 0.46 * bowl_score + synergy), 2)
    if primary_role == "Batting All-Rounder":
        return round(_clamp(0.68 * bat_score + 0.32 * bowl_score + 2.5), 2)
    if primary_role == "Bowler":
        return bowl_score if bowl_score is not None else bat_score
    # Batters / WKs should not be dragged down by rare occasional overs
    if primary_role in ("Batter", "Wicketkeeper-Batter", "Finisher"):
        return bat_score if bat_score is not None else bowl_score
    return round(_clamp(0.88 * bat_score + 0.12 * bowl_score), 2)


def _compute_empirical_benchmarks(db: Session) -> dict[str, dict[str, float]]:
    """Compute corpus-wide T20 benchmarks dynamically from real ingested IPL/T20 data."""
    stats = (
        db.query(PlayerCompetitionStat)
        .filter(PlayerCompetitionStat.window_type == "career_t20", PlayerCompetitionStat.matches >= 10)
        .all()
    )
    if len(stats) < 40:
        return DEFAULT_BENCHMARKS

    tot_r = sum(s.runs for s in stats)
    tot_bf = sum(s.balls_faced for s in stats)
    tot_outs = sum(s.dismissals for s in stats)
    tot_bb = sum(s.balls_bowled for s in stats)
    tot_rc = sum(s.runs_conceded for s in stats)
    tot_wk = sum(s.wickets for s in stats)
    tot_bd = sum(s.bowl_dots for s in stats)

    pp_b = sum(s.pp_bowl_balls for s in stats)
    pp_r = sum(s.pp_bowl_runs for s in stats)
    mid_b = sum(s.mid_bowl_balls for s in stats)
    mid_r = sum(s.mid_bowl_runs for s in stats)
    d_b = sum(s.death_bowl_balls for s in stats)
    d_r = sum(s.death_bowl_runs for s in stats)

    bench = {k: dict(v) for k, v in DEFAULT_BENCHMARKS.items()}
    if tot_bf > 0:
        overall_sr = (tot_r * 100.0) / tot_bf
        overall_avg = tot_r / max(1, tot_outs)
        bench["overall_bat"] = {"bat_avg": round(overall_avg, 2), "bat_sr": round(overall_sr, 2)}
        # Shift role priors smoothly based on observed overall T20 scoring environment
        sr_shift = overall_sr - 130.0
        bench["opener"]["bat_sr"] = round(132.0 + sr_shift, 2)
        bench["top_order"]["bat_sr"] = round(130.0 + sr_shift, 2)
        bench["middle_order"]["bat_sr"] = round(132.0 + sr_shift, 2)
        bench["finisher"]["bat_sr"] = round(146.0 + sr_shift, 2)

    if tot_bb > 0:
        bench["overall_bowl"] = {
            "econ": round((tot_rc * 6.0) / tot_bb, 3),
            "sr": round(tot_bb / max(1, tot_wk), 2),
            "avg": round(tot_rc / max(1, tot_wk), 2),
            "dot_pct": round((tot_bd * 100.0) / tot_bb, 2),
        }
    if pp_b > 100:
        bench["pp_bowl"]["econ"] = round((pp_r * 6.0) / pp_b, 3)
    if mid_b > 100:
        bench["mid_bowl"]["econ"] = round((mid_r * 6.0) / mid_b, 3)
    if d_b > 100:
        bench["death_bowl"]["econ"] = round((d_r * 6.0) / d_b, 3)
    return bench


def compute_all_player_analytics(db: Session) -> dict[str, Any]:
    """
    Recompute role classifications, expected runs, runs prevented, fixed 35/25/20/10/10 ratings,
    proportional weight redistribution for players without IPL/T20I experience, proven vs potential,
    uncertainty intervals, and confidence scores for EVERY player in the database.
    """
    bench = _compute_empirical_benchmarks(db)
    comp_strength = {c.code: c.strength_multiplier for c in db.query(Competition).all()}

    players = db.query(Player).all()
    all_stats = db.query(PlayerCompetitionStat).all()
    stats_by_player: dict[int, dict[str, PlayerCompetitionStat]] = {}
    for st in all_stats:
        stats_by_player.setdefault(st.player_id, {})[st.window_type] = st

    # First pass: compute raw component scores & overall ratings
    rated_rows = []
    for p in players:
        pmap = stats_by_player.get(p.id, {})
        career = pmap.get("career_t20")
        ipl3 = pmap.get("ipl_last3")
        rec12 = pmap.get("recent_12m")
        other = pmap.get("other_t20")
        intl = pmap.get("international_t20")
        ipl_all = pmap.get("comp:IPL")
        t20i_all = pmap.get("comp:T20I")

        primary_role, secondary_role, band = classify_role(career, p.is_wicketkeeper)
        p.primary_role = primary_role
        p.secondary_role = secondary_role
        p.batting_band = band
        p.typical_batting_position = career.avg_bat_position if career else None
        p.total_t20_matches = career.matches if career else 0
        p.total_ipl_matches = ipl_all.matches if ipl_all else 0
        p.total_t20i_matches = t20i_all.matches if t20i_all else 0

        # Average competition strength for 'other_t20' and 'recent_12m'
        other_comps = [k.split(":")[1] for k in pmap if k.startswith("comp:") and k not in ("comp:IPL", "comp:T20I", "comp:HUNDRED")]
        if other_comps:
            other_str = float(np.average(
                [comp_strength.get(c, 0.85) for c in other_comps],
                weights=[max(1, pmap[f"comp:{c}"].matches) for c in other_comps],
            ))
        else:
            other_str = 0.85

        window_defs = [
            ("recent_12m", rec12, max(0.84, other_str if (ipl3 is None) else 0.94)),
            ("ipl_last3", ipl3, comp_strength.get("IPL", 1.00)),
            ("other_t20", other, other_str),
            ("career_t20", career, 0.92 if (ipl_all and ipl_all.matches >= 15) else other_str),
            ("international_t20", intl, comp_strength.get("T20I", 0.96)),
        ]

        comp_scores: dict[str, dict[str, Any]] = {}
        applicable_w_sum = 0.0
        weighted_score_sum = 0.0
        bat_vals, bat_ws = [], []
        bowl_vals, bowl_ws = [], []
        available_windows = []
        missing_windows = []

        for wkey, wst, wstr in window_defs:
            base_w = FIXED_WEIGHTS[wkey]
            if wst is None or wst.matches == 0:
                missing_windows.append(wkey)
                comp_scores[wkey] = {
                    "base_weight": base_w,
                    "effective_weight": 0.0,
                    "score_10": None,
                    "bat_score_10": None,
                    "bowl_score_10": None,
                    "matches": 0,
                    "status": "unavailable_redistributed",
                    "competition_strength": round(wstr, 3),
                }
                continue

            b_sc, b_det = compute_window_batting_score(wst, band or "middle_order", bench, wstr)
            w_sc, w_det = compute_window_bowling_score(wst, bench, wstr)
            if b_sc is not None:
                wst.batting_impact = b_sc
                wst.expected_runs_above_bench = b_det.get("exp_runs_above_bench")
                wst.finishing_index = b_det.get("finishing_index")
            if w_sc is not None:
                wst.bowling_impact = w_sc
                wst.runs_prevented = w_det.get("runs_prevented")

            comb = _combine_bat_bowl(primary_role, b_sc, w_sc, wst.balls_faced or 0, wst.balls_bowled or 0)
            if comb is None:
                missing_windows.append(wkey)
                comp_scores[wkey] = {
                    "base_weight": base_w,
                    "effective_weight": 0.0,
                    "score_10": None,
                    "matches": wst.matches,
                    "status": "insufficient_sample_redistributed",
                    "competition_strength": round(wstr, 3),
                }
                continue

            # Convert 0..100 index -> 1.0..10.0 rating scale (50 benchmark -> 6.0 solid T20 starter, 85 -> 8.8 elite)
            score_10 = round(max(2.0, min(9.8, 2.2 + (comb / 100.0) * 7.5)), 4)
            # Sample-size confidence discount within window (stronger shrinkage so tiny samples don't outrank 200-match veterans!)
            eff_sample = (wst.balls_faced or 0) / 30.0 + (wst.balls_bowled or 0) / 24.0
            win_reliability = min(1.0, 0.30 + 0.70 * (1.0 - math.exp(-eff_sample / 6.0)))
            eff_w_raw = base_w * win_reliability

            applicable_w_sum += eff_w_raw
            weighted_score_sum += eff_w_raw * score_10
            available_windows.append(wkey)

            if b_sc is not None:
                b10 = max(2.0, min(9.8, 2.2 + (b_sc / 100.0) * 7.5))
                bat_vals.append(b10)
                bat_ws.append(eff_w_raw)
            if w_sc is not None:
                w10 = max(2.0, min(9.8, 2.2 + (w_sc / 100.0) * 7.5))
                bowl_vals.append(w10)
                bowl_ws.append(eff_w_raw)

            comp_scores[wkey] = {
                "base_weight": base_w,
                "effective_weight_raw": round(eff_w_raw, 4),
                "effective_weight": 0.0,  # filled after normalization
                "score_10": round(score_10, 3),
                "bat_score_10": round(max(2.0, min(9.8, 2.2 + (b_sc / 100.0) * 7.5)), 3) if b_sc is not None else None,
                "bowl_score_10": round(max(2.0, min(9.8, 2.2 + (w_sc / 100.0) * 7.5)), 3) if w_sc is not None else None,
                "matches": wst.matches,
                "balls_faced": wst.balls_faced,
                "balls_bowled": wst.balls_bowled,
                "runs": wst.runs,
                "wickets": wst.wickets,
                "competition_strength": round(wstr, 3),
                "reliability_factor": round(win_reliability, 3),
                "status": "applied",
            }

        # Normalize effective weights proportionally to sum to 1.00
        if applicable_w_sum > 0:
            for wk in available_windows:
                comp_scores[wk]["effective_weight"] = round(comp_scores[wk]["effective_weight_raw"] / applicable_w_sum, 4)
            proven_rating = round(weighted_score_sum / applicable_w_sum, 4)
        else:
            proven_rating = None

        bat_rating = round(float(np.average(bat_vals, weights=bat_ws)), 3) if bat_vals else None
        bowl_rating = round(float(np.average(bowl_vals, weights=bowl_ws)), 3) if bowl_vals else None
        recent_rating = comp_scores["recent_12m"]["score_10"]

        # Data confidence (0..1): CRITICAL FIX — genuine 0 matches MUST stay 0.0 (never floored to 0.05 or 0.50!)
        total_m = career.matches if career else 0
        if total_m <= 0 and len(available_windows) == 0:
            conf = 0.0
        else:
            sample_conf = 1.0 - math.exp(-total_m / 24.0)
            window_cov = len(available_windows) / 5.0
            recency_conf = 1.0 if p.is_active_recent else 0.72
            conf = round(max(0.0, min(0.99, (0.50 * sample_conf + 0.30 * window_cov + 0.20 * recency_conf))), 3)

        # Statistical uncertainty (±95% CI width in rating points)
        uncertainty = round(max(0.18, 1.45 * (1.0 - (1.0 - math.exp(-total_m / 24.0)) * 0.78)), 3)

        # Separate Projected Potential (especially relevant for young/uncapped/domestic players)
        potential_rating = None
        if proven_rating is not None:
            # Boost potential if strong recent trend relative to career OR strong domestic efficiency in small sample
            rec_delta = ((recent_rating - proven_rating) * 0.45) if recent_rating is not None else 0.0
            uncapped_upside = 0.35 if (p.is_capped is False and total_m < 35 and proven_rating >= 6.0) else 0.0
            potential_rating = round(max(2.5, min(9.8, proven_rating + max(0.0, rec_delta) + uncapped_upside)), 3)

        # Strengths & Weaknesses (purely data-derived, zero fabrication)
        strengths, weaknesses = _derive_sw_tags(career, ipl3, rec12, band, bench)

        p.proven_rating = round(proven_rating, 3) if proven_rating is not None else None
        p.overall_rating = round(proven_rating, 3) if proven_rating is not None else None
        p.potential_rating = potential_rating
        p.batting_rating = bat_rating
        p.bowling_rating = bowl_rating
        p.recent_form_rating = recent_rating
        p.data_confidence = conf
        p.rating_uncertainty = uncertainty
        p.rating_breakdown = {
            "methodology_version": get_settings().default_methodology_version,
            "formula": "Weighted average across applicable windows (35% Recent 12m, 25% Last 3 IPL, 20% Other T20, 10% Career T20, 10% T20I) with proportional redistribution and empirical Bayes shrinkage.",
            "overlap_disclosure": WINDOW_OVERLAP_NOTES,
            "components": comp_scores,
            "applicable_windows": available_windows,
            "missing_redistributed_windows": missing_windows,
            "proven_rating": p.overall_rating,
            "potential_rating": potential_rating,
            "uncertainty_95_ci": [
                round(max(1.0, p.overall_rating - uncertainty), 2) if p.overall_rating else None,
                round(min(10.0, p.overall_rating + uncertainty), 2) if p.overall_rating else None,
            ],
            "hundred_format_note": (
                f"Separate 100-ball record available ({pmap['hundred'].matches} matches) — excluded from T20 totals."
                if "hundred" in pmap else None
            ),
            "strengths": strengths,
            "weaknesses": weaknesses,
            "benchmarks_used": bench,
        }
        if p.overall_rating is not None:
            rated_rows.append(p)

    db.commit()
    return {
        "players_rated": len(rated_rows),
        "players_total": len(players),
        "benchmarks": bench,
    }


def _derive_sw_tags(
    career: Optional[PlayerCompetitionStat],
    ipl3: Optional[PlayerCompetitionStat],
    rec12: Optional[PlayerCompetitionStat],
    band: Optional[str],
    bench: dict[str, dict[str, float]],
) -> tuple[list[str], list[str]]:
    strengths: list[str] = []
    weaknesses: list[str] = []
    if career is None:
        return strengths, ["Insufficient T20 ball-by-ball history"]

    b = bench.get(band or "middle_order", DEFAULT_BENCHMARKS["middle_order"])
    if (career.balls_faced or 0) >= 80:
        if (career.bat_sr or 0) >= b["bat_sr"] + 12:
            strengths.append(f"Elite scoring rate ({career.bat_sr:.1f} SR vs {b['bat_sr']:.1f} role benchmark)")
        elif (career.bat_sr or 0) <= b["bat_sr"] - 10:
            weaknesses.append(f"Below-benchmark strike rate ({career.bat_sr:.1f} SR vs {b['bat_sr']:.1f} role benchmark)")
        if (career.bat_avg or 0) >= b["bat_avg"] + 6:
            strengths.append(f"High batting reliability (Avg {career.bat_avg:.1f})")
        if (career.death_balls or 0) >= 40 and (career.death_runs * 100.0 / career.death_balls) >= 168:
            strengths.append(f"Explosive death-overs batting ({career.death_runs * 100.0 / career.death_balls:.1f} SR)")
        if (career.pp_balls or 0) >= 60 and (career.pp_runs * 100.0 / career.pp_balls) >= 136:
            strengths.append(f"Fast powerplay starter ({career.pp_runs * 100.0 / career.pp_balls:.1f} PP SR)")
        if (career.chase_balls or 0) >= 60 and (career.chase_runs * 100.0 / career.chase_balls) >= 138:
            strengths.append("Strong run-chase tempo")

    if (career.balls_bowled or 0) >= 90:
        if (career.bowl_econ or 99) <= bench["overall_bowl"]["econ"] - 0.65:
            strengths.append(f"Economical bowler ({career.bowl_econ:.2f} RPO vs {bench['overall_bowl']['econ']:.2f} benchmark)")
        elif (career.bowl_econ or 0) >= bench["overall_bowl"]["econ"] + 0.75:
            weaknesses.append(f"Expensive economy ({career.bowl_econ:.2f} RPO)")
        if (career.bowl_sr or 99) <= 17.5:
            strengths.append(f"Potent wicket-taker (SR {career.bowl_sr:.1f})")
        if (career.death_bowl_balls or 0) >= 60:
            de = career.death_bowl_runs * 6.0 / career.death_bowl_balls
            if de <= 9.0:
                strengths.append(f"High-value death bowler ({de:.2f} death econ)")
            elif de >= 10.6:
                weaknesses.append(f"Vulnerable at the death ({de:.2f} death econ)")
        if (career.pp_bowl_balls or 0) >= 60:
            pe = career.pp_bowl_runs * 6.0 / career.pp_bowl_balls
            if pe <= 7.2:
                strengths.append(f"Tight powerplay control ({pe:.2f} PP econ)")

    if rec12 and rec12.matches >= 5 and ipl3 and ipl3.matches >= 5:
        if (rec12.batting_impact or 50) >= (ipl3.batting_impact or 50) + 10:
            strengths.append("Upward recent 12-month batting trend")
        elif (rec12.batting_impact or 50) <= (ipl3.batting_impact or 50) - 12:
            weaknesses.append("Dip in recent 12-month batting form")

    if (career.matches or 0) < 12:
        weaknesses.append(f"Small verified T20 sample ({career.matches} matches) — wider uncertainty band")
    return strengths[:5], weaknesses[:4]
