"""
Cricket Evaluation Engine V2 (IPL-SI-v2.0) — Calibrated 100-Point Team Scoring System.

Key mathematical & cricket fixes over V1 (IPL-SI-v1.0):
  1. Zero-confidence bug FIXED: genuine 0.0 confidence stays 0.0 (never coerced to 0.50!).
  2. Realistic 20-over bowling plan (`bowling_planner.py`): Powerplay (6), Middle (9), Death (5),
     max 4 overs/bowler — NO MORE naive top-3 averaging that could double-count one bowler across 12 overs!
  3. Eliminates all-rounder double-counting: `all_rounders` rewards specialist two-way QUALITY
     (harmonic/min synergy), NOT raw headcount, while `team_balance_flexibility` separately measures redundancy!
  4. Reduces `recent_t20_form` overlap double-counting (7 pts instead of 10 pts, focused on form momentum
     delta vs career baseline since recent_12m is already 35% of individual ratings!).
  5. Redistributes the 100 points transparently based on T20 phase leverage (6 PP / 9 Mid / 5 Death):
       - Top-order batting (pos 1-3):       12.0 pts
       - Middle-order batting (pos 4-6):    11.0 pts
       - Finishing ability (pos 5-8):       10.0 pts
       - Powerplay bowling (6 ov plan):     10.0 pts
       - Middle-overs bowling (9 ov plan):  11.0 pts
       - Death bowling (5 high-lev ov):     14.0 pts
       - All-rounders (two-way quality):     8.0 pts
       - Recent form (momentum + form):      7.0 pts
       - Team balance & flexibility:        10.0 pts
       - Bench & Impact Player:              7.0 pts
       TOTAL =                              100.0 pts
  6. Explicitly flags unknown nationality (NEVER treated as Indian!) and low-confidence players.
"""
from __future__ import annotations

from typing import Any, Optional

from app.services.bowling_planner import allocate_20_overs

TEAM_CATEGORIES_V2: list[tuple[str, str, float]] = [
    ("top_order_batting", "Top-order batting", 12.0),
    ("middle_order_batting", "Middle-order batting", 11.0),
    ("finishing_ability", "Finishing ability", 10.0),
    ("powerplay_bowling", "Powerplay bowling (6-over plan)", 10.0),
    ("middle_overs_bowling", "Middle-overs bowling (9-over plan)", 11.0),
    ("death_bowling", "Death bowling (5-over plan)", 14.0),
    ("all_rounders", "All-rounders (two-way quality)", 8.0),
    ("recent_t20_form", "Recent T20 form (momentum)", 7.0),
    ("team_balance_flexibility", "Team balance and flexibility", 10.0),
    ("bench_impact_player", "Bench strength and Impact Player", 7.0),
]


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def _safe_conf(p: dict[str, Any]) -> float:
    """CRITICAL FIX over V1: NEVER coerce genuine 0.0 confidence to 0.50!"""
    raw = p.get("data_confidence")
    if raw is None:
        return 0.0
    return max(0.0, min(1.0, float(raw)))


def _norm_rating_v2(r: Optional[float], fallback: float = 4.2) -> float:
    """Map 2.2..9.2 rating scale to 0..1 with realistic separation across IPL squads."""
    val = float(r) if r is not None else fallback
    return _clamp01((val - 2.2) / 7.0)


def _avg(vals: list[float], fallback: float = 0.0) -> float:
    return (sum(vals) / len(vals)) if vals else fallback


def _is_genuine_bowler(p: dict[str, Any]) -> bool:
    matches = max(1, int(p.get("total_t20_matches") or 1))
    bb = float(p.get("career_balls_bowled") or 0)
    bpm = bb / matches
    return (
        p.get("primary_role") in ("Bowler", "All-Rounder", "Batting All-Rounder")
        or (bpm >= 5.5 and bb >= 120)
        or (bpm >= 9.0 and bb >= 60 and p.get("bowling_rating") is not None)
    )


def evaluate_team_v2(
    xi_res: dict[str, Any],
    squad_players: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Evaluate a team using V2 calibrated 100-point rubric + realistic 20-over bowling plan.
    Preserves exact zero confidence when missing (never converts 0 -> 0.5!).
    """
    xi = xi_res.get("playing_xi") or []
    bench = xi_res.get("bench") or []
    best_imp = xi_res.get("best_impact_player")
    is_legal = bool(xi_res.get("is_legal", False))
    compliance_status = xi_res.get("compliance_status") or ("strict_legal" if is_legal else "non_compliant_excluded")
    warnings = list(xi_res.get("eligibility_warnings") or xi_res.get("violated_constraints") or [])
    is_provisional = (compliance_status == "provisional_non_compliant" and len(xi) > 0)

    # Check unknown nationality transparency (never silently conflated with Indian!)
    unknown_nat_players = [
        p.get("official_name", str(p.get("id")))
        for p in xi
        if not p.get("nationality")
    ]
    if unknown_nat_players:
        warnings.append(
            f"Unknown nationality (not assumed Indian/overseas): {', '.join(unknown_nat_players[:5])}"
            + (f" (+{len(unknown_nat_players) - 5} more)" if len(unknown_nat_players) > 5 else "")
        )

    if (not is_legal and not is_provisional) or len(xi) == 0:
        empty_cats = {
            k: {
                "label": lbl, "score": 0.0, "max_score": mx, "pct": 0.0,
                "players": [], "supporting_stats": {}, "strengths": [],
                "limitations": warnings or ["No evaluable Playing XI"],
                "confidence": 0.0, "explanation": "Squad excluded or insufficient data under V2 evaluation.",
            }
            for k, lbl, mx in TEAM_CATEGORIES_V2
        }
        return {
            "methodology_version": "IPL-SI-v2.0",
            "total_score": 0.0,
            "confidence_score": 0.0,
            "is_legal_xi": False,
            "category_scores": empty_cats,
            "bowling_plan": None,
            "tactical_summary": {
                "compliance_status": compliance_status,
                "eligibility_warnings": warnings,
                "strengths": [],
                "weaknesses": warnings or ["Non-compliant squad"],
                "verdict_note": "Excluded under strict IPL mode or insufficient verified player data.",
            },
        }

    # Realistic 20-over phase bowling allocation (with Impact Player bowler where helpful)
    bowling_plan = allocate_20_overs(xi, impact_player=best_imp, include_impact_bowler=True)
    phase_u = bowling_plan["phase_effectiveness_unit"]
    warnings.extend(bowling_plan.get("warnings") or [])

    # 1. Top-order batting (positions 1-3, 12 pts)
    top_3 = xi[:3]
    top_u = _avg([_norm_rating_v2(p.get("batting_rating") if p.get("batting_rating") is not None else p.get("overall_rating")) for p in top_3])
    top_score = round(top_u * 12.0, 4)

    # 2. Middle-order batting (positions 4-6, 11 pts)
    mid_3 = xi[3:6]
    mid_u = _avg([_norm_rating_v2(p.get("batting_rating") if p.get("batting_rating") is not None else p.get("overall_rating")) for p in mid_3])
    mid_score = round(mid_u * 11.0, 4)

    # 3. Finishing ability (positions 5-8, 10 pts)
    fin_pool = xi[4:8]
    fin_u = _avg([_norm_rating_v2(p.get("finishing_score") if p.get("finishing_score") is not None else p.get("batting_rating")) for p in fin_pool])
    fin_score = round(fin_u * 10.0, 4)

    # 4-6. Bowling phases strictly from REAL 20-over allocated bowling plan! (10 / 11 / 14 pts)
    pp_score = round(phase_u["powerplay"] * 10.0, 4)
    mid_b_score = round(phase_u["middle"] * 11.0, 4)
    death_score = round(phase_u["death"] * 14.0, 4)

    # 7. All-rounders — TRUE two-way specialist quality (8 pts), NO headcount stacking bonus!
    ar_pool = [p for p in xi if p.get("primary_role") in ("All-Rounder", "Batting All-Rounder")]
    if ar_pool:
        # Geometric-mean quality favors genuine bat+bowl contributors over weak part-timers
        ar_qualities = []
        for p in ar_pool:
            bu = _norm_rating_v2(p.get("batting_rating"))
            wu = _norm_rating_v2(p.get("bowling_rating"))
            two_way = (bu * wu) ** 0.5
            ar_qualities.append(two_way)
        ar_qualities.sort(reverse=True)
        # Top 2 genuine all-rounders carry full quality weight (no bonus for stacking 5 mediocre ARs!)
        ar_u = _avg(ar_qualities[:2])
    else:
        ar_u = 0.25
    ar_score = round(_clamp01(ar_u) * 8.0, 4)

    # 8. Recent form momentum (7 pts — trimmed from 10 to reduce overlap with 35% individual window!)
    rec_vals = []
    for p in xi:
        rf = p.get("recent_form_rating") if p.get("recent_form_rating") is not None else p.get("overall_rating")
        ovr = p.get("overall_rating") or rf or 4.5
        # Blend 70% level + 30% positive/negative trend delta vs career baseline
        base_u = _norm_rating_v2(rf)
        delta_u = max(-0.15, min(0.15, ((float(rf or ovr) - float(ovr)) / 5.0)))
        rec_vals.append(_clamp01(base_u * 0.85 + (0.5 + delta_u) * 0.15))
    rec_score = round(_avg(rec_vals) * 7.0, 4)

    # 9. Team balance & flexibility (10 pts — separated from specialist quality!)
    n_bowlers = sum(1 for p in xi if _is_genuine_bowler(p))
    n_bat_depth = sum(1 for p in xi[:7] if (p.get("batting_rating") or 0) >= 5.5)
    n_wks = sum(1 for p in xi if p.get("is_wicketkeeper"))
    n_os = sum(1 for p in xi if p.get("is_overseas"))
    bowl_redundancy = 1.0 if n_bowlers >= 6 else (0.65 if n_bowlers == 5 else max(0.15, n_bowlers * 0.12))
    bat_depth = min(1.0, n_bat_depth / 7.0)
    wk_cover = 1.0 if n_wks >= 2 else (0.80 if n_wks == 1 else 0.0)
    os_flex = 1.0 if n_os <= 3 else (0.82 if n_os == 4 else 0.35)
    # Optional LHB/RHB balance term ONLY when >=5/7 batting_hand values are actually verified!
    known_h = [p.get("batting_hand") for p in xi[:7] if p.get("batting_hand")]
    if len(known_h) >= 5:
        l_cnt = sum(1 for h in known_h if str(h).upper().startswith("L"))
        lhb_term = max(0.0, 1.0 - abs((l_cnt / len(known_h)) - 0.43) / 0.50)
        bal_u = 0.28 * bowl_redundancy + 0.26 * bat_depth + 0.14 * wk_cover + 0.14 * os_flex + 0.18 * lhb_term
    else:
        bal_u = 0.34 * bowl_redundancy + 0.32 * bat_depth + 0.18 * wk_cover + 0.16 * os_flex
    bal_score = round(_clamp01(bal_u) * 10.0, 4)

    # 10. Bench strength & Impact Player (7 pts — Impact Player materially affects modern IPL!)
    imp_u = _norm_rating_v2(best_imp.get("overall_rating")) if best_imp else 0.20
    bench_top = sorted(bench, key=lambda p: float(p.get("overall_rating") or 0), reverse=True)[:4]
    bench_u = _avg([_norm_rating_v2(p.get("overall_rating")) for p in bench_top], 0.25)
    bi_score = round(_clamp01(0.62 * imp_u + 0.38 * bench_u) * 7.0, 4)

    # CRITICAL FIX: true zero-preserving confidence average across XI!
    xi_conf = round(_avg([_safe_conf(p) for p in xi], 0.0), 3)

    def _pnames(plist: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"id": p.get("id"), "name": p.get("official_name"), "rating": round(float(p.get("overall_rating") or 0), 2)} for p in plist]

    def _phase_bowlers(pkey: str) -> list[dict[str, Any]]:
        return [
            {"id": b["player_id"], "name": f"{b['name']} ({b[pkey]} ov)", "rating": b[pkey.replace("_overs", "_score")]}
            for b in bowling_plan["bowlers"] if b[pkey] > 0
        ]

    cat_scores = {
        "top_order_batting": {
            "label": "Top-order batting", "score": top_score, "max_score": 12.0, "pct": round((top_score / 12.0) * 100.0, 1),
            "players": _pnames(top_3), "supporting_stats": {},
            "strengths": ["High-impact top 3" if top_score >= 8.4 else "Solid top order"],
            "limitations": [] if top_score >= 7.0 else ["Top-order output below elite IPL benchmark"],
            "confidence": round(_avg([_safe_conf(p) for p in top_3], 0.0), 3),
            "explanation": f"V2: Positions 1–3 ({', '.join(p['official_name'] for p in top_3)}).",
        },
        "middle_order_batting": {
            "label": "Middle-order batting", "score": mid_score, "max_score": 11.0, "pct": round((mid_score / 11.0) * 100.0, 1),
            "players": _pnames(mid_3), "supporting_stats": {},
            "strengths": ["Balanced middle order" if mid_score >= 7.5 else "Adequate transition"],
            "limitations": [] if mid_score >= 6.4 else ["Middle-overs scoring stability lags benchmark"],
            "confidence": round(_avg([_safe_conf(p) for p in mid_3], 0.0), 3),
            "explanation": f"V2: Positions 4–6 ({', '.join(p['official_name'] for p in mid_3)}).",
        },
        "finishing_ability": {
            "label": "Finishing ability", "score": fin_score, "max_score": 10.0, "pct": round((fin_score / 10.0) * 100.0, 1),
            "players": _pnames(fin_pool), "supporting_stats": {},
            "strengths": ["Strong death-overs hitting" if fin_score >= 6.8 else "Competent closing depth"],
            "limitations": [] if fin_score >= 5.6 else ["Limited late-innings acceleration"],
            "confidence": round(_avg([_safe_conf(p) for p in fin_pool], 0.0), 3),
            "explanation": f"V2: Positions 5–8 finishing indices ({', '.join(p['official_name'] for p in fin_pool)}).",
        },
        "powerplay_bowling": {
            "label": "Powerplay bowling (6-over plan)", "score": pp_score, "max_score": 10.0, "pct": round((pp_score / 10.0) * 100.0, 1),
            "players": _phase_bowlers("pp_overs"),
            "supporting_stats": {"overs_allocated": bowling_plan["phase_totals"]["powerplay"], "eff_10": bowling_plan["phase_effectiveness_10"]["powerplay"]},
            "strengths": ["Strong 6-over new-ball plan" if pp_score >= 6.5 else "Adequate PP plan"],
            "limitations": [] if bowling_plan["phase_totals"]["powerplay"] == 6 else ["Powerplay overs shortfall"],
            "confidence": xi_conf,
            "explanation": f"V2: Over-weighted effectiveness of actual 6-over powerplay plan (max 4 overs/bowler total).",
        },
        "middle_overs_bowling": {
            "label": "Middle-overs bowling (9-over plan)", "score": mid_b_score, "max_score": 11.0, "pct": round((mid_b_score / 11.0) * 100.0, 1),
            "players": _phase_bowlers("mid_overs"),
            "supporting_stats": {"overs_allocated": bowling_plan["phase_totals"]["middle"], "eff_10": bowling_plan["phase_effectiveness_10"]["middle"]},
            "strengths": ["Effective 9-over middle squeeze" if mid_b_score >= 7.2 else "Solid middle control"],
            "limitations": [] if bowling_plan["phase_totals"]["middle"] == 9 else ["Middle overs shortfall"],
            "confidence": xi_conf,
            "explanation": f"V2: Over-weighted effectiveness of actual 9-over middle plan (overs 7–15).",
        },
        "death_bowling": {
            "label": "Death bowling (5-over plan)", "score": death_score, "max_score": 14.0, "pct": round((death_score / 14.0) * 100.0, 1),
            "players": _phase_bowlers("death_overs"),
            "supporting_stats": {"overs_allocated": bowling_plan["phase_totals"]["death"], "eff_10": bowling_plan["phase_effectiveness_10"]["death"]},
            "strengths": ["Elite 5-over death closing" if death_score >= 9.0 else "Workable death plan"],
            "limitations": [] if death_score >= 7.5 else ["Death overs vulnerable under 16–20 pressure"],
            "confidence": xi_conf,
            "explanation": f"V2: Over-weighted effectiveness of actual 5-over death plan (overs 16–20, max 2/bowler soft cap).",
        },
        "all_rounders": {
            "label": "All-rounders (two-way quality)", "score": ar_score, "max_score": 8.0, "pct": round((ar_score / 8.0) * 100.0, 1),
            "players": _pnames(ar_pool[:3]), "supporting_stats": {"ar_count": len(ar_pool)},
            "strengths": [f"{len(ar_pool)} two-way player(s) scored on bat×bowl geometric quality"] if ar_pool else ["Specialist XI"],
            "limitations": [] if ar_pool else ["No genuine two-way all-rounder in XI"],
            "confidence": round(_avg([_safe_conf(p) for p in ar_pool], 0.0), 3),
            "explanation": "V2: Top-2 all-rounders scored on sqrt(bat × bowl) specialist quality — zero bonus for stacking mediocre ARs.",
        },
        "recent_t20_form": {
            "label": "Recent T20 form (momentum)", "score": rec_score, "max_score": 7.0, "pct": round((rec_score / 7.0) * 100.0, 1),
            "players": _pnames(sorted(xi, key=lambda p: float(p.get("recent_form_rating") or 0), reverse=True)[:4]),
            "supporting_stats": {"overlap_note": "Reduced from 10 to 7 pts vs V1 to curb 35% individual-window double-counting."},
            "strengths": ["Positive recent momentum" if rec_score >= 4.7 else "Steady form baseline"],
            "limitations": [] if rec_score >= 3.8 else ["Multiple starters entering off muted 12m form"],
            "confidence": xi_conf,
            "explanation": "V2: Reduced-weight recent form + trend delta vs career rating to reduce overlap with 35% individual window.",
        },
        "team_balance_flexibility": {
            "label": "Team balance and flexibility", "score": bal_score, "max_score": 10.0, "pct": round((bal_score / 10.0) * 100.0, 1),
            "players": [],
            "supporting_stats": {"bowling_options": n_bowlers, "bat_depth_top7": n_bat_depth, "wks": n_wks, "overseas": n_os},
            "strengths": [f"{n_bowlers} bowling options, {n_bat_depth}/7 capable batters"],
            "limitations": [] if n_bowlers >= 6 else ["Limited insurance beyond 5 bowling options"],
            "confidence": xi_conf,
            "explanation": "V2: Measures bowling redundancy, batting depth, WK cover, OS slot flex (+ LHB/RHB when >=5/7 verified).",
        },
        "bench_impact_player": {
            "label": "Bench strength and Impact Player", "score": bi_score, "max_score": 7.0, "pct": round((bi_score / 7.0) * 100.0, 1),
            "players": _pnames(([best_imp] if best_imp else []) + bench_top[:3]),
            "supporting_stats": {"bench_count": len(bench), "impact_player": best_imp["official_name"] if best_imp else None},
            "strengths": [f"Impact Player: {best_imp['official_name']}"] if best_imp else [],
            "limitations": [] if len(bench) >= 4 else ["Thin reserve bench"],
            "confidence": xi_conf,
            "explanation": "V2: 62% eligible Impact Player + 38% top-4 bench reserves.",
        },
    }

    total_score = round(sum(c["score"] for c in cat_scores.values()), 6)
    ranked_cats = sorted(cat_scores.items(), key=lambda kv: kv[1]["pct"], reverse=True)
    return {
        "methodology_version": "IPL-SI-v2.0",
        "total_score": total_score,
        "confidence_score": xi_conf,
        "is_legal_xi": is_legal,
        "category_scores": cat_scores,
        "bowling_plan": bowling_plan,
        "tactical_summary": {
            "compliance_status": compliance_status,
            "eligibility_warnings": warnings,
            "unknown_nationality_players": unknown_nat_players,
            "strengths": [f"{v['label']} ({v['score']:.1f}/{v['max_score']:.0f})" for _, v in ranked_cats[:3]],
            "weaknesses": [f"{v['label']} ({v['score']:.1f}/{v['max_score']:.0f})" for _, v in ranked_cats[-2:]],
            "verdict_note": (
                f"V2 {total_score:.2f}/100 · Bowling plan {bowling_plan['total_overs_allocated']}/20 ov "
                f"(PP {bowling_plan['phase_effectiveness_10']['powerplay']}, Mid {bowling_plan['phase_effectiveness_10']['middle']}, "
                f"Death {bowling_plan['phase_effectiveness_10']['death']})."
            ),
        },
    }
