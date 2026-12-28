from typing import Any

# All 10 mandatory pitch and match conditions (Section 13)
CONDITIONS: list[dict[str, Any]] = [
    {
        "code": "flat_batting",
        "name": "Flat batting pitch",
        "evidence_type": "historical_phase_profile",
        "description": "True bounce, short boundaries, high par (190+). Maximizes power-hitting depth and death-overs containment.",
        "recommended_xi_mode": "batting_heavy",
        "weights": {"top": 0.22, "mid": 0.16, "fin": 0.22, "pp_b": 0.10, "mid_b": 0.08, "death_b": 0.16, "ar": 0.03, "rec": 0.03},
    },
    {
        "code": "spin_friendly",
        "name": "Spin-friendly pitch",
        "evidence_type": "historical_phase_profile",
        "description": "Dry turning surface aiding middle-overs control (par 145–165). Rewards middle-overs wickets and strong batters against slow bowling.",
        "recommended_xi_mode": "spin_friendly",
        "weights": {"top": 0.12, "mid": 0.20, "fin": 0.10, "pp_b": 0.10, "mid_b": 0.24, "death_b": 0.08, "ar": 0.12, "rec": 0.04},
    },
    {
        "code": "pace_friendly",
        "name": "Pace-friendly pitch",
        "evidence_type": "historical_phase_profile",
        "description": "Seam movement, bounce and carry. Rewards new-ball control, resilient top-order batters, and hard-length death bowlers.",
        "recommended_xi_mode": "pace_friendly",
        "weights": {"top": 0.20, "mid": 0.12, "fin": 0.10, "pp_b": 0.24, "mid_b": 0.08, "death_b": 0.16, "ar": 0.06, "rec": 0.04},
    },
    {
        "code": "slow_low",
        "name": "Slow and low pitch",
        "evidence_type": "historical_phase_profile",
        "description": "Two-paced surface where cutters, change-ups and strike rotation outperform brute force.",
        "recommended_xi_mode": "bowling_heavy",
        "weights": {"top": 0.12, "mid": 0.20, "fin": 0.10, "pp_b": 0.12, "mid_b": 0.20, "death_b": 0.14, "ar": 0.08, "rec": 0.04},
    },
    {
        "code": "high_scoring",
        "name": "High-scoring venue",
        "evidence_type": "historical_venue_benchmark",
        "description": "Venues averaging 185+ first innings (e.g., Chinnaswamy / Wankhede / Uppal style).",
        "recommended_xi_mode": "batting_heavy",
        "weights": {"top": 0.20, "mid": 0.14, "fin": 0.22, "pp_b": 0.08, "mid_b": 0.06, "death_b": 0.20, "ar": 0.05, "rec": 0.05},
    },
    {
        "code": "low_scoring",
        "name": "Low-scoring venue",
        "evidence_type": "historical_venue_benchmark",
        "description": "Venues averaging <=155 first innings (defending totals & dot-ball pressure dominate).",
        "recommended_xi_mode": "bowling_heavy",
        "weights": {"top": 0.14, "mid": 0.18, "fin": 0.08, "pp_b": 0.18, "mid_b": 0.20, "death_b": 0.12, "ar": 0.06, "rec": 0.04},
    },
    {
        "code": "dew_conditions",
        "name": "Dew conditions",
        "evidence_type": "hypothetical_tactical_scenario",
        "description": "Heavy evening dew neutralizes finger-spin grip and favors deep chasing lineups and yorker-heavy pacers.",
        "recommended_xi_mode": "bowl_first",
        "weights": {"top": 0.18, "mid": 0.16, "fin": 0.20, "pp_b": 0.12, "mid_b": 0.06, "death_b": 0.18, "ar": 0.06, "rec": 0.04},
    },
    {
        "code": "knockout",
        "name": "High-pressure knockout",
        "evidence_type": "hypothetical_tactical_scenario",
        "description": "Qualifier/Eliminator pressure amplifies death bowling, recent form, balance, and verified knockout experience.",
        "recommended_xi_mode": "balanced",
        "weights": {"top": 0.14, "mid": 0.12, "fin": 0.12, "pp_b": 0.12, "mid_b": 0.10, "death_b": 0.18, "ar": 0.08, "rec": 0.14},
    },
    {
        "code": "ipl_final",
        "name": "IPL final",
        "evidence_type": "hypothetical_tactical_scenario",
        "description": "Peak-stakes championship test rewarding zero weak links, death bowling, recent form, and all-round balance.",
        "recommended_xi_mode": "balanced",
        "weights": {"top": 0.13, "mid": 0.13, "fin": 0.12, "pp_b": 0.13, "mid_b": 0.11, "death_b": 0.19, "ar": 0.09, "rec": 0.10},
    },
    {
        "code": "neutral_ipl",
        "name": "Neutral IPL venue",
        "evidence_type": "historical_venue_benchmark",
        "description": "Balanced Indian T20 surface with average par (~170–175) and equal pace/spin utility.",
        "recommended_xi_mode": "balanced",
        "weights": {"top": 0.14, "mid": 0.14, "fin": 0.14, "pp_b": 0.13, "mid_b": 0.12, "death_b": 0.15, "ar": 0.09, "rec": 0.09},
    },
]


def evaluate_team_pitches(
    category_scores: dict[str, Any],
    playing_xis: dict[str, Any],
) -> dict[str, Any]:
    """Rate a team out of 10 across all 10 mandatory pitch/condition scenarios."""
    def _pct(key: str) -> float:
        c = category_scores.get(key) or {}
        mx = float(c.get("max_score") or 10.0)
        return float(c.get("score") or 0.0) / max(1e-9, mx)

    vals = {
        "top": _pct("top_order_batting"),
        "mid": _pct("middle_order_batting"),
        "fin": _pct("finishing_ability"),
        "pp_b": _pct("powerplay_bowling"),
        "mid_b": _pct("middle_overs_bowling"),
        "death_b": _pct("death_bowling"),
        "ar": _pct("all_rounders"),
        "rec": _pct("recent_t20_form"),
        "bal": _pct("team_balance_flexibility"),
        "bi": _pct("bench_impact_player"),
    }

    out: dict[str, Any] = {}
    for cond in CONDITIONS:
        w = cond["weights"]
        raw = sum(w[k] * vals[k] for k in w)
        # Blend slight team-balance boost on knockout/final
        if cond["code"] in ("knockout", "ipl_final"):
            raw = 0.88 * raw + 0.12 * vals["bal"]
        score_10 = round(max(1.0, min(10.0, raw * 10.0)), 2)

        # Tactical advantages & disadvantages
        ranked_deps = sorted(w.items(), key=lambda kv: kv[1] * (vals[kv[0]] - 0.55), reverse=True)
        label_map = {
            "top": "Top-order batting", "mid": "Middle-order batting", "fin": "Finishing firepower",
            "pp_b": "Powerplay bowling", "mid_b": "Middle-overs bowling", "death_b": "Death bowling",
            "ar": "All-rounder depth", "rec": "Recent T20 form",
        }
        pros = [label_map[k] for k, _ in ranked_deps[:2] if vals[k] >= 0.58]
        cons = [label_map[k] for k, _ in ranked_deps[-2:] if vals[k] < 0.58]

        rec_mode = cond["recommended_xi_mode"]
        xi_info = playing_xis.get(rec_mode) or playing_xis.get("balanced") or {}
        out[cond["code"]] = {
            "code": cond["code"],
            "name": cond["name"],
            "score_10": score_10,
            "evidence_type": cond["evidence_type"],
            "description": cond["description"],
            "recommended_xi_mode": rec_mode,
            "recommended_xi_avg_rating": xi_info.get("xi_avg_rating"),
            "advantages": pros or ["No standout mismatch"],
            "disadvantages": cons or ["No major structural vulnerability"],
        }
    return out
