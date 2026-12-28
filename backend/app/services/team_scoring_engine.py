from typing import Any, Optional

# Fixed mandatory 100-point team evaluation weights (Section 12)
TEAM_CATEGORIES: list[tuple[str, str, float]] = [
    ("top_order_batting", "Top-order batting", 10.0),
    ("middle_order_batting", "Middle-order batting", 10.0),
    ("finishing_ability", "Finishing ability", 10.0),
    ("powerplay_bowling", "Powerplay bowling", 10.0),
    ("middle_overs_bowling", "Middle-overs bowling", 10.0),
    ("death_bowling", "Death bowling", 15.0),
    ("all_rounders", "All-rounders", 10.0),
    ("recent_t20_form", "Recent T20 form", 10.0),
    ("team_balance_flexibility", "Team balance and flexibility", 10.0),
    ("bench_impact_player", "Bench strength and Impact Player", 5.0),
]

TIE_BREAKER_ORDER = [
    ("death_bowling", "Death bowling"),
    ("team_balance_flexibility", "Overall team balance"),
    ("recent_t20_form", "Recent T20 form"),
    ("middle_overs_bowling", "Middle-overs wicket-taking"),
    ("pitch_versatility", "Performance across different conditions"),
]


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _norm_rating_to_unit(r: Optional[float]) -> float:
    """Convert 2.0..9.8 player rating scale to 0.0..1.0 linearly & consistently across all teams."""
    if r is None:
        return 0.40
    return _clamp((float(r) - 2.2) / 7.2, 0.0, 1.0)


def _avg(vals: list[float], fallback: float = 0.45) -> float:
    return sum(vals) / len(vals) if vals else fallback


def evaluate_team_from_xi(
    balanced_xi_res: dict[str, Any],
    squad_players: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Evaluate a team on the exact fixed 100-point methodology:
      Top-order 10, Middle-order 10, Finishing 10, PP bowl 10, Mid bowl 10,
      Death bowl 15, All-rounders 10, Recent form 10, Balance/flex 10, Bench/Impact 5.
    Strictly uses the strongest legal Playing XI + eligible Impact Player so bench stars
    blocked by overseas limits do NOT receive inflated starter credit.
    """
    xi = balanced_xi_res.get("playing_xi", [])
    bench = balanced_xi_res.get("bench", [])
    best_imp = balanced_xi_res.get("best_impact_player")
    is_legal = bool(balanced_xi_res.get("is_legal", False))
    compliance_status = balanced_xi_res.get("compliance_status") or ("strict_legal" if is_legal else "non_compliant_excluded")
    eligibility_warnings = list(balanced_xi_res.get("eligibility_warnings") or balanced_xi_res.get("violated_constraints") or [])
    is_provisional = (compliance_status == "provisional_non_compliant" and len(xi) > 0)

    if (not is_legal and not is_provisional) or len(xi) == 0:
        # Strict mode excluded team OR genuinely zero-player insufficient data
        cats = {}
        for key, label, max_pts in TEAM_CATEGORIES:
            cats[key] = {
                "label": label,
                "score": 0.0,
                "max_score": max_pts,
                "pct": 0.0,
                "players": [],
                "supporting_stats": {},
                "strengths": [],
                "limitations": eligibility_warnings or ["Illegal or incomplete XI"],
                "confidence": 0.0,
                "explanation": f"Cannot award {label} score: {'; '.join(eligibility_warnings) if eligibility_warnings else 'no evaluable XI available'}.",
            }
        return {
            "total_score": 0.0,
            "confidence_score": 0.0,
            "is_legal_xi": False,
            "category_scores": cats,
            "tactical_summary": {
                "compliance_status": compliance_status,
                "eligibility_warnings": eligibility_warnings,
                "strengths": [],
                "weaknesses": eligibility_warnings or ["Illegal squad"],
                "verdict_note": "Squad excluded under strict IPL-compliant mode." if compliance_status == "non_compliant_excluded" else "Insufficient verified player data to evaluate squad.",
            },
        }

    # Include Impact Player as 12th active contributor only for batting/bowling depth & bench category
    def _top_k_avg(cands: list[dict[str, Any]], key: str, k: int, fallback: float = 5.0) -> tuple[float, list[dict[str, Any]]]:
        ordered = sorted(cands, key=lambda p: float(p.get(key) or fallback), reverse=True)[:k]
        if not ordered:
            return _norm_rating_to_unit(fallback), []
        return _avg([_norm_rating_to_unit(float(p.get(key) or fallback)) for p in ordered]), ordered

    # 1. Top-order batting (batting positions 1–3)
    top_3 = xi[:3]
    top_u = _avg([_norm_rating_to_unit(p.get("batting_rating") or p.get("overall_rating")) for p in top_3])
    top_sr = [float(p["career_bat_sr"]) for p in top_3 if p.get("career_bat_sr")]
    top_score = round(top_u * 10.0, 4)

    # 2. Middle-order batting (positions 4–6)
    mid_3 = xi[3:6]
    mid_u = _avg([_norm_rating_to_unit(p.get("batting_rating") or p.get("overall_rating")) for p in mid_3])
    mid_score = round(mid_u * 10.0, 4)

    # 3. Finishing ability (positions 5–8 + finishing index)
    fin_pool = xi[4:8]
    fin_vals = []
    for p in fin_pool:
        br = _norm_rating_to_unit(p.get("finishing_score") or p.get("batting_rating") or p.get("overall_rating"))
        fin_vals.append(br)
    fin_score = round(_avg(fin_vals) * 10.0, 4)

    # Genuine bowlers in XI (workload-rate based; recognizes Stoinis/Jacks/Dube while excluding occasional batters)
    bowlers = [
        p for p in xi
        if p.get("primary_role") in ("Bowler", "All-Rounder", "Batting All-Rounder")
        or (float(p.get("career_balls_bowled") or 0) >= 120
            and float(p.get("career_balls_bowled") or 0) / max(1, int(p.get("total_t20_matches") or 1)) >= 5.5)
        or (float(p.get("career_balls_bowled") or 0) / max(1, int(p.get("total_t20_matches") or 1)) >= 9.0
            and float(p.get("career_balls_bowled") or 0) >= 60)
    ]

    # 4. Powerplay bowling (top 3 PP bowling profiles in XI)
    pp_u, pp_top = _top_k_avg(bowlers, "pp_bowl_score", 3, 5.2)
    pp_score = round(pp_u * 10.0, 4)

    # 5. Middle-overs bowling (top 3 middle-overs bowling profiles in XI)
    mb_u, mb_top = _top_k_avg(bowlers, "mid_bowl_score", 3, 5.2)
    mb_score = round(mb_u * 10.0, 4)

    # 6. Death bowling (15 pts! Highest single weight in mandatory rubric)
    db_u, db_top = _top_k_avg(bowlers, "death_bowl_score", 3, 5.0)
    db_bonus = 0.04 if sum(1 for p in db_top if float(p.get("death_bowl_balls") or 0) >= 60) >= 2 else 0.0
    db_score = round(_clamp(db_u + db_bonus) * 15.0, 4)

    # 7. All-rounders (10 pts)
    ar_pool = [p for p in xi if p.get("primary_role") in ("All-Rounder", "Batting All-Rounder")]
    if ar_pool:
        ar_ratings = sorted([_norm_rating_to_unit(p.get("overall_rating")) for p in ar_pool], reverse=True)
        ar_depth = min(1.0, len(ar_pool) / 2.5)
        ar_u = 0.72 * _avg(ar_ratings[:3]) + 0.28 * ar_depth
    else:
        ar_u = 0.30
    ar_score = round(_clamp(ar_u) * 10.0, 4)

    # 8. Recent T20 form (10 pts — weighted across XI starters)
    rec_vals = [_norm_rating_to_unit(p.get("recent_form_rating") or p.get("overall_rating")) for p in xi]
    rec_score = round(_avg(rec_vals) * 10.0, 4)

    # 9. Team balance and flexibility (10 pts)
    n_bowlers = len(bowlers)
    n_batters_6 = sum(1 for p in xi[:7] if (p.get("batting_rating") or 0) >= 5.5)
    n_wks = sum(1 for p in xi if p.get("is_wicketkeeper"))
    n_os = sum(1 for p in xi if p.get("is_overseas"))
    depth_score = min(1.0, max(0.0, (n_bowlers - 4) / 2.5))  # 5=0.4, 6=0.8, 7=1.0
    bat_depth = min(1.0, n_batters_6 / 7.0)
    wk_flex = 1.0 if n_wks >= 2 else (0.78 if n_wks == 1 else 0.0)
    os_flex = 1.0 if n_os <= 3 else 0.85  # Indian-core bonus allows overseas Impact Player flexibility
    role_cov = 1.0 if (len(top_3) == 3 and len(mid_3) == 3 and len(bowlers) >= 5) else 0.65
    bal_u = 0.32 * depth_score + 0.28 * bat_depth + 0.14 * wk_flex + 0.10 * os_flex + 0.16 * role_cov
    bal_score = round(_clamp(bal_u) * 10.0, 4)

    # 10. Bench strength and Impact Player (5 pts)
    imp_u = _norm_rating_to_unit(best_imp.get("overall_rating")) if best_imp else 0.30
    bench_top = sorted(bench, key=lambda p: float(p.get("overall_rating") or 0), reverse=True)[:4]
    bench_u = _avg([_norm_rating_to_unit(p.get("overall_rating")) for p in bench_top], 0.30)
    bi_score = round(_clamp(0.58 * imp_u + 0.42 * bench_u) * 5.0, 4)

    # Average confidence (CRITICAL FIX: preserve genuine 0.0 confidence instead of coercing to 0.5!)
    def _conf(p: dict[str, Any]) -> float:
        raw = p.get("data_confidence")
        return 0.0 if raw is None else max(0.0, min(1.0, float(raw)))

    xi_conf = round(_avg([_conf(p) for p in xi], 0.0), 3)

    def _pnames(plist: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"id": p["id"], "name": p["official_name"], "rating": round(float(p.get("overall_rating") or 0), 2)} for p in plist]

    cat_scores = {
        "top_order_batting": {
            "label": "Top-order batting",
            "score": top_score,
            "max_score": 10.0,
            "pct": round(top_score * 10.0, 1),
            "players": _pnames(top_3),
            "supporting_stats": {"avg_bat_sr": round(_avg(top_sr, 0.0), 1) if top_sr else None},
            "strengths": ["High-impact top 3" if top_score >= 7.0 else "Solid opening platform"],
            "limitations": ([] if top_score >= 6.0 else ["Top-order scoring rate or reliability lags elite benchmark"]),
            "confidence": round(_avg([_conf(p) for p in top_3], 0.0), 3),
            "explanation": f"Evaluated from batting positions 1–3 ({', '.join(p['official_name'] for p in top_3)}) using role-adjusted batting ratings.",
        },
        "middle_order_batting": {
            "label": "Middle-order batting",
            "score": mid_score,
            "max_score": 10.0,
            "pct": round(mid_score * 10.0, 1),
            "players": _pnames(mid_3),
            "supporting_stats": {},
            "strengths": ["Balanced middle-order engine" if mid_score >= 6.8 else "Adequate transition group"],
            "limitations": ([] if mid_score >= 6.0 else ["Middle overs stability or tempo needs reinforcement"]),
            "confidence": round(_avg([_conf(p) for p in mid_3], 0.0), 3),
            "explanation": f"Evaluated from positions 4–6 ({', '.join(p['official_name'] for p in mid_3)}) on middle-overs scoring and consistency.",
        },
        "finishing_ability": {
            "label": "Finishing ability",
            "score": fin_score,
            "max_score": 10.0,
            "pct": round(fin_score * 10.0, 1),
            "players": _pnames(fin_pool),
            "supporting_stats": {},
            "strengths": ["Dangerous late-innings acceleration" if fin_score >= 6.8 else "Competent closing depth"],
            "limitations": ([] if fin_score >= 5.8 else ["Limited proven death-overs hitting firepower"]),
            "confidence": round(_avg([_conf(p) for p in fin_pool], 0.0), 3),
            "explanation": f"Evaluated from positions 5–8 ({', '.join(p['official_name'] for p in fin_pool)}) using death-overs finishing indices.",
        },
        "powerplay_bowling": {
            "label": "Powerplay bowling",
            "score": pp_score,
            "max_score": 10.0,
            "pct": round(pp_score * 10.0, 1),
            "players": _pnames(pp_top),
            "supporting_stats": {},
            "strengths": ["Strong new-ball threat" if pp_score >= 6.8 else "Serviceable powerplay attack"],
            "limitations": ([] if pp_score >= 5.8 else ["Vulnerable to fast starts in overs 1–6"]),
            "confidence": round(_avg([_conf(p) for p in pp_top], 0.0), 3),
            "explanation": f"Based on top 3 powerplay bowling profiles in the legal XI ({', '.join(p['official_name'] for p in pp_top)}).",
        },
        "middle_overs_bowling": {
            "label": "Middle-overs bowling",
            "score": mb_score,
            "max_score": 10.0,
            "pct": round(mb_score * 10.0, 1),
            "players": _pnames(mb_top),
            "supporting_stats": {},
            "strengths": ["Effective overs 7–15 control & wickets" if mb_score >= 6.8 else "Adequate middle-overs bowling"],
            "limitations": ([] if mb_score >= 5.8 else ["Middle-overs wicket-taking ceiling is modest"]),
            "confidence": round(_avg([_conf(p) for p in mb_top], 0.0), 3),
            "explanation": f"Based on top 3 middle-overs bowling options ({', '.join(p['official_name'] for p in mb_top)}).",
        },
        "death_bowling": {
            "label": "Death bowling",
            "score": db_score,
            "max_score": 15.0,
            "pct": round((db_score / 15.0) * 100.0, 1),
            "players": _pnames(db_top),
            "supporting_stats": {"experienced_death_bowlers": sum(1 for p in db_top if float(p.get("death_bowl_balls") or 0) >= 60)},
            "strengths": ["Elite overs 16–20 containment" if db_score >= 10.2 else "Solid closing bowling group"],
            "limitations": ([] if db_score >= 8.5 else ["High risk at the death without multiple specialist options"]),
            "confidence": round(_avg([_conf(p) for p in db_top], 0.0), 3),
            "explanation": f"Highest-weighted category (15 pts). Derived from top 3 death bowlers ({', '.join(p['official_name'] for p in db_top)}) plus multi-specialist bonus.",
        },
        "all_rounders": {
            "label": "All-rounders",
            "score": ar_score,
            "max_score": 10.0,
            "pct": round(ar_score * 10.0, 1),
            "players": _pnames(ar_pool[:4]),
            "supporting_stats": {"all_rounder_count": len(ar_pool)},
            "strengths": [f"{len(ar_pool)} genuine two-way options in XI" if ar_pool else "Specialist-led XI"],
            "limitations": ([] if len(ar_pool) >= 2 else ["Thin all-rounder depth reduces tactical flexibility"]),
            "confidence": round(_avg([_conf(p) for p in ar_pool], 0.0), 3),
            "explanation": f"Measures quality and count of two-way contributors in the XI ({len(ar_pool)} identified).",
        },
        "recent_t20_form": {
            "label": "Recent T20 form",
            "score": rec_score,
            "max_score": 10.0,
            "pct": round(rec_score * 10.0, 1),
            "players": _pnames(sorted(xi, key=lambda p: float(p.get("recent_form_rating") or 0), reverse=True)[:4]),
            "supporting_stats": {},
            "strengths": ["Strong rolling 12-month momentum" if rec_score >= 6.8 else "Average current form"],
            "limitations": ([] if rec_score >= 5.8 else ["Multiple starters entering off muted 12-month T20 numbers"]),
            "confidence": xi_conf,
            "explanation": "Weighted rolling 12-month T20 form index across all 11 starters.",
        },
        "team_balance_flexibility": {
            "label": "Team balance and flexibility",
            "score": bal_score,
            "max_score": 10.0,
            "pct": round(bal_score * 10.0, 1),
            "players": [],
            "supporting_stats": {
                "bowling_options": n_bowlers,
                "capable_batters_top7": n_batters_6,
                "wicketkeepers_in_xi": n_wks,
                "overseas_in_xi": n_os,
            },
            "strengths": [f"{n_bowlers} bowling options, {n_batters_6}/7 batting depth"],
            "limitations": ([] if n_bowlers >= 6 else ["Only 5 genuine bowling options — little injury/off-day insurance"]),
            "confidence": xi_conf,
            "explanation": "Combines bowling redundancy (5 vs 6+ options), batting depth in top 7, WK cover, and overseas Impact Player flexibility.",
        },
        "bench_impact_player": {
            "label": "Bench strength and Impact Player",
            "score": bi_score,
            "max_score": 5.0,
            "pct": round((bi_score / 5.0) * 100.0, 1),
            "players": _pnames(([best_imp] if best_imp else []) + bench_top[:3]),
            "supporting_stats": {"bench_count": len(bench), "impact_eligible": best_imp["official_name"] if best_imp else None},
            "strengths": ([f"High-value Impact Player: {best_imp['official_name']}"] if best_imp else []),
            "limitations": ([] if len(bench) >= 4 else ["Shallow reserve bench beyond the starting XI"]),
            "confidence": xi_conf,
            "explanation": "58% weight on best rule-eligible Impact Player + 42% on top 4 reserve bench players.",
        },
    }

    total_score = round(sum(c["score"] for c in cat_scores.values()), 6)
    ranked_cats = sorted(cat_scores.items(), key=lambda kv: kv[1]["pct"], reverse=True)
    strengths_summary = [f"{v['label']} ({v['score']:.1f}/{v['max_score']:.0f})" for _, v in ranked_cats[:3]]
    weaknesses_summary = [f"{v['label']} ({v['score']:.1f}/{v['max_score']:.0f})" for _, v in ranked_cats[-2:]]

    return {
        "total_score": total_score,
        "confidence_score": xi_conf,
        "is_legal_xi": is_legal,
        "category_scores": cat_scores,
        "tactical_summary": {
            "compliance_status": compliance_status,
            "eligibility_warnings": eligibility_warnings,
            "strengths": strengths_summary,
            "weaknesses": weaknesses_summary,
            "verdict_note": (
                f"PROVISIONAL {total_score:.2f}/100 ({len(xi)} players, {n_bowlers} bowling options, {n_os} overseas). "
                f"Strict IPL warnings: {'; '.join(eligibility_warnings)}."
                if is_provisional
                else f"Total {total_score:.2f}/100 built on {n_bowlers} bowling options, {n_os} overseas starters, and Impact Player {best_imp['official_name'] if best_imp else 'N/A'}."
            ),
        },
    }
