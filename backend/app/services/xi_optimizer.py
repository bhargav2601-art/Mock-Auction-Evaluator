import math
from typing import Any, Optional
from ortools.sat.python import cp_model


TACTICAL_MODES = [
    "balanced",
    "batting_heavy",
    "bowling_heavy",
    "spin_friendly",
    "pace_friendly",
    "bat_first",
    "bowl_first",
]


def _is_genuine_bowler(p: dict[str, Any]) -> bool:
    matches = max(1, int(p.get("total_t20_matches") or 1))
    bb = float(p.get("career_balls_bowled") or 0)
    bpm = bb / matches
    return (
        p.get("primary_role") in ("Bowler", "All-Rounder", "Batting All-Rounder")
        or (bpm >= 5.5 and bb >= 120)
        or (bpm >= 9.0 and bb >= 60 and p.get("bowling_rating") is not None)
    )


def _is_part_time_or_better_bowler(p: dict[str, Any]) -> bool:
    matches = max(1, int(p.get("total_t20_matches") or 1))
    bb = float(p.get("career_balls_bowled") or 0)
    bpm = bb / matches
    return _is_genuine_bowler(p) or (bpm >= 4.0 and bb >= 48)


def _is_wicketkeeper(p: dict[str, Any]) -> bool:
    return bool(p.get("is_wicketkeeper") or p.get("is_wicketkeeper_override") or p.get("primary_role") == "Wicketkeeper-Batter")


def _batting_order_key(p: dict[str, Any]) -> float:
    pos = p.get("typical_batting_position")
    if pos is not None and pos > 0:
        return float(pos)
    band_map = {"opener": 1.5, "top_order": 3.0, "middle_order": 5.0, "finisher": 6.5, "lower_order": 9.0}
    if p.get("batting_band") in band_map:
        return band_map[p["batting_band"]]
    if p.get("primary_role") == "Bowler":
        return 9.5
    if p.get("primary_role") == "All-Rounder":
        return 6.5
    return 4.5


def _tactical_player_value(p: dict[str, Any], mode: str) -> float:
    overall = float(p.get("overall_rating") or 4.5)
    bat = float(p.get("batting_rating") or overall * 0.72)
    bowl = float(p.get("bowling_rating") or overall * 0.60)
    death_bowl = float(p.get("death_bowl_score") or 5.0)
    pp_bowl = float(p.get("pp_bowl_score") or 5.0)
    mid_bowl = float(p.get("mid_bowl_score") or 5.0)
    fin = float(p.get("finishing_score") or bat * 0.9)
    recent = float(p.get("recent_form_rating") or overall)
    bstyle = (p.get("bowling_style") or "").lower()
    bfam = (p.get("bowling_family") or "").lower()
    is_spin = bfam == "spin" or any(k in bstyle for k in ("spin", "orthodox", "legbreak", "offbreak", "chinaman"))
    is_pace = bfam == "pace" or any(k in bstyle for k in ("fast", "medium", "seam", "pace"))

    if mode == "batting_heavy":
        val = 0.55 * bat + 0.25 * overall + 0.20 * fin
    elif mode == "bowling_heavy":
        val = 0.55 * bowl + 0.25 * overall + 0.20 * death_bowl
    elif mode == "spin_friendly":
        val = 0.65 * overall + 0.20 * mid_bowl + 0.15 * bat
        if is_spin:
            val += 1.0
        elif _is_genuine_bowler(p) and not is_pace:
            # Neutral when pace/spin metadata unavailable
            val += 0.25
    elif mode == "pace_friendly":
        val = 0.65 * overall + 0.20 * pp_bowl + 0.15 * death_bowl
        if is_pace:
            val += 1.0
    elif mode == "bat_first":
        val = 0.50 * overall + 0.28 * bat + 0.22 * death_bowl
    elif mode == "bowl_first":
        val = 0.50 * overall + 0.26 * pp_bowl + 0.24 * float(p.get("chase_bat_score") or bat)
    else:  # balanced
        val = 0.72 * overall + 0.10 * recent + 0.09 * death_bowl + 0.09 * (bat if p.get("primary_role") != "Bowler" else bowl)

    # Small reward for multi-dimensional utility (all-rounders/WKs)
    if p.get("primary_role") == "All-Rounder":
        val += 0.22
    if _is_genuine_bowler(p) and float(p.get("death_bowl_balls", 0)) >= 40:
        val += 0.15
    return val


def _build_provisional_xi(
    available: list[dict[str, Any]],
    unavailable: list[dict[str, Any]],
    violations: list[str],
    os_limit: int,
    mode: str,
) -> dict[str, Any]:
    """
    Build a transparent best-available provisional XI when strict IPL legality
    cannot be satisfied (all-team mock auction mode). Clearly labels every violated
    constraint without fabricating missing players or statistics.
    """
    if not available:
        return {
            "mode": mode,
            "is_legal": False,
            "compliance_status": "insufficient_data",
            "violated_constraints": violations or ["No available players in squad."],
            "eligibility_warnings": violations or ["No available players in squad."],
            "playing_xi": [],
            "impact_player_options": [],
            "best_impact_player": None,
            "bench": [],
            "unavailable": unavailable,
            "strong_excluded_players": [],
            "overseas_count": 0,
            "overseas_limit": os_limit,
            "bowling_options_count": 0,
            "bowling_distribution": [],
            "captain": None,
            "wicketkeeper": None,
            "xi_avg_rating": None,
            "solver_status": "INSUFFICIENT_DATA",
        }

    # Select up to 11 players maximizing tactical value while prioritizing WK/bowlers when present
    target_n = min(11, len(available))
    scored = sorted(
        available,
        key=lambda p: (
            _tactical_player_value(p, mode)
            + (0.35 if _is_genuine_bowler(p) else 0.0)
            + (0.30 if _is_wicketkeeper(p) else 0.0)
        ),
        reverse=True,
    )
    xi_raw = [dict(p) for p in scored[:target_n]]
    bench_raw = [dict(p) for p in scored[target_n:]]
    xi_sorted = sorted(xi_raw, key=lambda p: (_batting_order_key(p), -(float(p.get("batting_rating") or 0))))
    for pos, p in enumerate(xi_sorted, start=1):
        p["batting_order"] = pos

    os_in_xi = sum(1 for p in xi_sorted if p.get("is_overseas", False))
    bowlers_in_xi = sum(1 for p in xi_sorted if _is_genuine_bowler(p))
    explicit_cap = next((p for p in xi_sorted if p.get("is_captain")), None)
    captain = explicit_cap or max(xi_sorted, key=lambda p: float(p.get("overall_rating") or 0))
    wk_candidates = [p for p in xi_sorted if _is_wicketkeeper(p)]
    wicketkeeper = max(wk_candidates, key=lambda p: float(p.get("overall_rating") or 0)) if wk_candidates else None

    imp_sorted = sorted(bench_raw, key=lambda p: _tactical_player_value(p, mode), reverse=True)
    imp_options = [
        {
            **cand,
            "impact_use_case": "Provisional Impact option (non-compliant squad)",
            "eligible_reason": "Best available bench substitute under provisional evaluation",
        }
        for cand in imp_sorted[:5]
    ]

    return {
        "mode": mode,
        "is_legal": False,
        "compliance_status": "provisional_non_compliant",
        "violated_constraints": violations,
        "eligibility_warnings": violations,
        "playing_xi": xi_sorted,
        "impact_player_options": imp_options,
        "best_impact_player": imp_options[0] if imp_options else None,
        "bench": sorted(bench_raw, key=lambda x: float(x.get("overall_rating") or 0), reverse=True),
        "unavailable": unavailable,
        "strong_excluded_players": [],
        "overseas_count": os_in_xi,
        "overseas_limit": os_limit,
        "bowling_options_count": bowlers_in_xi,
        "bowling_distribution": _allocate_bowling_overs(xi_sorted),
        "captain": {"id": captain["id"], "name": captain["official_name"]},
        "wicketkeeper": {"id": wicketkeeper["id"], "name": wicketkeeper["official_name"]} if wicketkeeper else None,
        "xi_avg_rating": round(sum(float(p.get("overall_rating") or 0) for p in xi_sorted) / len(xi_sorted), 3),
        "solver_status": "PROVISIONAL",
        "impact_rule_note": "Provisional XI generated for all-team mock auction comparison; strict IPL violations are listed above.",
    }


def optimize_playing_xi(
    squad_players: list[dict[str, Any]],
    rules: Optional[dict[str, Any]] = None,
    mode: str = "balanced",
    strict_mode: bool = False,
) -> dict[str, Any]:
    """
    Solve the strongest legal Playing XI using Google OR-Tools CP-SAT constraint programming.
    Enforces IPL regulations:
      - Exactly 11 players in XI
      - Max 4 overseas players in XI (configurable)
      - At least 1 wicketkeeper
      - At least 5 genuine bowling options (configurable)
      - Only available players
      - Best eligible Impact Player (must be Indian if XI has 4 overseas players!)
    When strict_mode=False (default all-team mock auction mode) and strict legality is
    impossible, builds a clearly-flagged provisional best-available XI instead of zeroing out.
    """
    rules = rules or {}
    os_limit = int(rules.get("overseas_xi_limit", 4))
    min_bowlers = int(rules.get("min_bowling_options", 5))
    require_wk = bool(rules.get("require_wicketkeeper", True))

    available = [p for p in squad_players if p.get("is_available", True)]
    unavailable = [p for p in squad_players if not p.get("is_available", True)]

    violations: list[str] = []
    if len(available) < 11:
        violations.append(f"Only {len(available)} available players in squad (minimum 11 required).")
    non_os_avail = [p for p in available if not p.get("is_overseas", False)]
    if len(non_os_avail) < (11 - os_limit):
        violations.append(
            f"Only {len(non_os_avail)} non-overseas players available; need at least {11 - os_limit} to satisfy max {os_limit} overseas rule."
        )
    wk_avail = [p for p in available if _is_wicketkeeper(p)]
    if require_wk and len(wk_avail) < 1:
        violations.append("No designated wicketkeeper available in squad.")
    bowl_avail = [p for p in available if _is_genuine_bowler(p)]
    if len(bowl_avail) < min_bowlers:
        violations.append(
            f"Only {len(bowl_avail)} genuine bowling options available (minimum {min_bowlers} required)."
        )

    if violations:
        if not strict_mode and len(available) > 0:
            return _build_provisional_xi(available, unavailable, violations, os_limit, mode)
        return {
            "mode": mode,
            "is_legal": False,
            "compliance_status": "insufficient_data" if len(available) == 0 else "non_compliant_excluded",
            "violated_constraints": violations,
            "eligibility_warnings": violations,
            "playing_xi": [],
            "impact_player_options": [],
            "best_impact_player": None,
            "bench": sorted(available, key=lambda x: float(x.get("overall_rating") or 0), reverse=True),
            "unavailable": unavailable,
            "strong_excluded_players": [],
            "overseas_count": 0,
            "overseas_limit": os_limit,
            "bowling_options_count": 0,
            "captain": None,
            "wicketkeeper": None,
            "solver_status": "INFEASIBLE",
        }

    # Build CP-SAT model
    model = cp_model.CpModel()
    n = len(available)
    x = [model.NewBoolVar(f"p_{i}") for i in range(n)]

    # Exactly 11 players
    model.Add(sum(x) == 11)

    # Overseas limit
    model.Add(sum(x[i] for i in range(n) if available[i].get("is_overseas", False)) <= os_limit)

    # Wicketkeeper requirement
    if require_wk:
        model.Add(sum(x[i] for i in range(n) if _is_wicketkeeper(available[i])) >= 1)

    # Minimum genuine bowling options
    model.Add(sum(x[i] for i in range(n) if _is_genuine_bowler(available[i])) >= min_bowlers)

    # Role balance constraints (softened cleanly when squad is tight)
    top_order_pool = [i for i in range(n) if available[i].get("batting_band") in ("opener", "top_order")]
    if len(top_order_pool) >= 3:
        model.Add(sum(x[i] for i in top_order_pool) >= 2)
    fin_mid_pool = [i for i in range(n) if available[i].get("batting_band") in ("middle_order", "finisher")]
    if len(fin_mid_pool) >= 3:
        model.Add(sum(x[i] for i in fin_mid_pool) >= 2)

    # Objective: maximize scaled tactical utility + bonus for depth & balance
    SCALE = 1000
    obj_terms = []
    for i, p in enumerate(available):
        val = _tactical_player_value(p, mode)
        obj_terms.append(int(round(val * SCALE)) * x[i])

    # Bonus for fielding 6th bowling option (flexibility)
    extra_bowl = model.NewBoolVar("sixth_bowler")
    model.Add(sum(x[i] for i in range(n) if _is_genuine_bowler(available[i])) >= min_bowlers + 1).OnlyEnforceIf(extra_bowl)
    model.Add(sum(x[i] for i in range(n) if _is_genuine_bowler(available[i])) <= min_bowlers).OnlyEnforceIf(extra_bowl.Not())
    obj_terms.append(int(0.45 * SCALE) * extra_bowl)

    # Small penalty for picking > 4 pure lower-order bowlers with weak batting
    pure_tail = [i for i in range(n) if available[i].get("primary_role") == "Bowler" and float(available[i].get("batting_rating") or 3.5) < 5.2]
    if len(pure_tail) > 4:
        model.Add(sum(x[i] for i in pure_tail) <= (5 if mode == "bowling_heavy" else 4))

    model.Maximize(sum(obj_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5.0
    solver.parameters.num_search_workers = 1  # Strictly deterministic!
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # Retry without soft top/middle-order constraints
        model2 = cp_model.CpModel()
        x2 = [model2.NewBoolVar(f"p_{i}") for i in range(n)]
        model2.Add(sum(x2) == 11)
        model2.Add(sum(x2[i] for i in range(n) if available[i].get("is_overseas", False)) <= os_limit)
        if require_wk:
            model2.Add(sum(x2[i] for i in range(n) if _is_wicketkeeper(available[i])) >= 1)
        model2.Add(sum(x2[i] for i in range(n) if _is_genuine_bowler(available[i])) >= min_bowlers)
        model2.Maximize(sum(int(round(_tactical_player_value(available[i], mode) * SCALE)) * x2[i] for i in range(n)))
        solver2 = cp_model.CpSolver()
        solver2.parameters.max_time_in_seconds = 5.0
        solver2.parameters.num_search_workers = 1
        status = solver2.Solve(model2)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            if not strict_mode and len(available) > 0:
                return _build_provisional_xi(
                    available, unavailable,
                    ["Optimizer could not satisfy strict IPL combination rules simultaneously."],
                    os_limit, mode,
                )
            return {
                "mode": mode,
                "is_legal": False,
                "compliance_status": "non_compliant_excluded",
                "violated_constraints": ["Optimizer could not find a feasible XI under the configured rules."],
                "eligibility_warnings": ["Optimizer could not find a feasible XI under the configured rules."],
                "playing_xi": [],
                "impact_player_options": [],
                "best_impact_player": None,
                "bench": available,
                "unavailable": unavailable,
                "strong_excluded_players": [],
                "overseas_count": 0,
                "overseas_limit": os_limit,
                "bowling_options_count": 0,
                "captain": None,
                "wicketkeeper": None,
                "solver_status": "INFEASIBLE",
            }
        chosen_idx = [i for i in range(n) if solver2.Value(x2[i]) == 1]
    else:
        chosen_idx = [i for i in range(n) if solver.Value(x[i]) == 1]

    xi_raw = [dict(available[i]) for i in chosen_idx]
    bench_raw = [dict(available[i]) for i in range(n) if i not in set(chosen_idx)]

    # Order realistic batting order 1..11
    xi_sorted = sorted(xi_raw, key=lambda p: (_batting_order_key(p), -(float(p.get("batting_rating") or 0))))
    for pos, p in enumerate(xi_sorted, start=1):
        p["batting_order"] = pos

    overseas_in_xi = sum(1 for p in xi_sorted if p.get("is_overseas", False))
    bowlers_in_xi = sum(1 for p in xi_sorted if _is_genuine_bowler(p))

    # Captain: explicit override, else highest-rated experienced starter
    explicit_cap = next((p for p in xi_sorted if p.get("is_captain")), None)
    captain = explicit_cap or max(
        xi_sorted,
        key=lambda p: (float(p.get("overall_rating") or 0) + min(0.6, (p.get("total_ipl_matches") or 0) / 150.0)),
    )
    # Wicketkeeper: best WK inside XI
    wk_candidates = [p for p in xi_sorted if _is_wicketkeeper(p)]
    wicketkeeper = max(wk_candidates, key=lambda p: float(p.get("overall_rating") or 0)) if wk_candidates else None

    # Impact Player selection (respecting BCCI overseas Impact Player regulation!)
    os_remaining = os_limit - overseas_in_xi
    eligible_imp = [
        p for p in bench_raw
        if (not p.get("is_overseas", False)) or os_remaining > 0
    ]
    eligible_imp_sorted = sorted(eligible_imp, key=lambda p: _tactical_player_value(p, mode), reverse=True)
    imp_options = []
    for cand in eligible_imp_sorted[:5]:
        use_case = "Batting boost (chasing / collapse)" if cand.get("primary_role") in ("Batter", "Finisher", "Wicketkeeper-Batter") else (
            "Extra specialist bowler (defending)" if cand.get("primary_role") == "Bowler" else "Flexible two-way Impact substitute"
        )
        imp_options.append({
            **cand,
            "impact_use_case": use_case,
            "eligible_reason": (
                "Indian player — always eligible" if not cand.get("is_overseas", False)
                else f"Overseas slot open ({overseas_in_xi}/{os_limit} overseas in XI)"
            ),
        })

    # Strong players who could not fit into the legal XI (bench with high rating)
    min_xi_rating = min(float(p.get("overall_rating") or 0) for p in xi_sorted)
    strong_excluded = [
        {
            **p,
            "exclusion_reason": (
                f"Blocked by overseas limit ({overseas_in_xi}/{os_limit} overseas starters already selected)"
                if p.get("is_overseas", False) and overseas_in_xi >= os_limit
                else "Role/balance trade-off relative to chosen combination"
            ),
        }
        for p in sorted(bench_raw, key=lambda x: float(x.get("overall_rating") or 0), reverse=True)
        if float(p.get("overall_rating") or 0) >= min_xi_rating - 0.15
    ][:5]

    # Realistic 20-over phase bowling allocation (PP 6, Middle 9, Death 5; max 4/bowler)
    from app.services.bowling_planner import allocate_20_overs
    best_imp_obj = imp_options[0] if imp_options else None
    bowling_plan = allocate_20_overs(xi_sorted, impact_player=best_imp_obj, include_impact_bowler=True)
    bowling_distribution = bowling_plan["bowlers"]
    bat_first_imp = next((c for c in imp_options if c.get("primary_role") in ("Bowler", "All-Rounder")), best_imp_obj)
    bowl_first_imp = next((c for c in imp_options if c.get("primary_role") in ("Batter", "Finisher", "Wicketkeeper-Batter", "Batting All-Rounder")), best_imp_obj)

    return {
        "mode": mode,
        "is_legal": True,
        "compliance_status": "strict_legal",
        "violated_constraints": [],
        "eligibility_warnings": [],
        "playing_xi": xi_sorted,
        "impact_player_options": imp_options,
        "best_impact_player": best_imp_obj,
        "impact_by_innings": {
            "bat_first_sub": bat_first_imp["official_name"] if bat_first_imp else None,
            "bowl_first_sub": bowl_first_imp["official_name"] if bowl_first_imp else None,
        },
        "bench": sorted(bench_raw, key=lambda x: float(x.get("overall_rating") or 0), reverse=True),
        "unavailable": unavailable,
        "strong_excluded_players": strong_excluded,
        "overseas_count": overseas_in_xi,
        "overseas_limit": os_limit,
        "bowling_options_count": bowlers_in_xi,
        "bowling_plan": bowling_plan,
        "bowling_distribution": bowling_distribution,
        "captain": {"id": captain["id"], "name": captain["official_name"]},
        "wicketkeeper": {"id": wicketkeeper["id"], "name": wicketkeeper["official_name"]} if wicketkeeper else None,
        "xi_avg_rating": round(sum(float(p.get("overall_rating") or 0) for p in xi_sorted) / 11.0, 3),
        "solver_status": "OPTIMAL" if status == cp_model.OPTIMAL else "FEASIBLE",
        "impact_rule_note": (
            f"XI has {overseas_in_xi}/{os_limit} overseas players — Impact Player must be Indian."
            if overseas_in_xi >= os_limit
            else f"XI has {overseas_in_xi}/{os_limit} overseas players — either Indian or overseas Impact Player eligible."
        ),
    }


def _allocate_bowling_overs(xi: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bowlers = [p for p in xi if _is_part_time_or_better_bowler(p)]
    bowlers.sort(key=lambda p: float(p.get("bowling_rating") or 4.0), reverse=True)
    alloc = []
    remaining = 20
    for i, b in enumerate(bowlers[:6]):
        if remaining <= 0:
            break
        overs = 4 if i < 4 else min(4, remaining)
        if len(bowlers) >= 6 and i == 4:
            overs = min(2, remaining)
        remaining -= overs
        alloc.append({
            "player_id": b["id"],
            "name": b["official_name"],
            "role": b["primary_role"],
            "overs": overs,
            "bowling_rating": round(float(b.get("bowling_rating") or 0), 2),
        })
    if remaining > 0 and alloc:
        alloc[-1]["overs"] = min(4, alloc[-1]["overs"] + remaining)
    return alloc


def generate_all_tactical_xis(
    squad_players: list[dict[str, Any]],
    rules: Optional[dict[str, Any]] = None,
    strict_mode: bool = False,
) -> dict[str, Any]:
    out = {
        mode: optimize_playing_xi(squad_players, rules=rules, mode=mode, strict_mode=strict_mode)
        for mode in TACTICAL_MODES
    }
    # Also attach exact user-submitted XI & batting order (never silently reordered or replaced!)
    out["submitted"] = evaluate_submitted_xi(squad_players, rules=rules)
    return out


def evaluate_submitted_xi(
    squad_players: list[dict[str, Any]],
    rules: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Evaluate the EXACT user-submitted Playing XI (first 11 non-impact players, preserving exact
    batting order!) without silently reordering or replacing any player.
    Reports every IPL legality violation AND concrete recommended corrections.
    """
    from app.services.bowling_planner import allocate_20_overs

    rules = rules or {}
    os_limit = int(rules.get("overseas_xi_limit", 4))
    min_bowlers = int(rules.get("min_bowling_options", 5))
    require_wk = bool(rules.get("require_wicketkeeper", True))

    starters = [dict(p) for p in squad_players[:11]]
    bench = [dict(p) for p in squad_players[11:]]
    for idx, p in enumerate(starters, start=1):
        p["batting_order"] = idx

    violations: list[str] = []
    recommendations: list[str] = []
    unknown_nat = [p.get("official_name", str(p.get("id"))) for p in starters if not p.get("nationality")]

    if len(starters) < 11:
        violations.append(f"Submitted XI has only {len(starters)} player(s) (minimum 11 required).")
        recommendations.append(f"Add {11 - len(starters)} eligible player(s) to complete a legal XI.")

    os_in_xi = sum(1 for p in starters if p.get("is_overseas", False))
    if os_in_xi > os_limit:
        violations.append(f"Submitted XI has {os_in_xi} overseas players (max {os_limit} allowed).")
        recommendations.append(f"Replace {os_in_xi - os_limit} overseas starter(s) with non-overseas bench player(s).")

    wk_list = [p for p in starters if _is_wicketkeeper(p)]
    if require_wk and len(wk_list) < 1:
        violations.append("Submitted XI has no designated wicketkeeper.")
        wk_bench = [p for p in bench if _is_wicketkeeper(p)]
        recommendations.append(
            f"Bring in bench wicketkeeper {wk_bench[0]['official_name']}."
            if wk_bench
            else "Draft or designate a verified wicketkeeper."
        )

    bowlers_in_xi = [p for p in starters if _is_genuine_bowler(p)]
    if len(bowlers_in_xi) < min_bowlers:
        violations.append(f"Submitted XI has only {len(bowlers_in_xi)} genuine bowling option(s) (minimum {min_bowlers} required).")
        bowl_bench = [p for p in bench if _is_genuine_bowler(p)]
        if bowl_bench:
            recommendations.append(f"Add bench bowler(s): {', '.join(p['official_name'] for p in bowl_bench[:2])}.")
        else:
            recommendations.append("Add genuine bowler(s) or all-rounder(s) to cover 20 legal overs.")

    if unknown_nat:
        recommendations.append(
            f"Verify nationality for {', '.join(unknown_nat[:4])} so overseas cap is audited accurately."
        )

    # Impact player options respecting overseas cap
    os_rem = os_limit - os_in_xi
    eligible_imp = [p for p in bench if (not p.get("is_overseas", False)) or os_rem > 0]
    bat_first_imp = max(
        (p for p in eligible_imp if p.get("primary_role") in ("Bowler", "All-Rounder")),
        key=lambda p: float(p.get("bowling_rating") or p.get("overall_rating") or 0),
        default=(eligible_imp[0] if eligible_imp else None),
    )
    bowl_first_imp = max(
        (p for p in eligible_imp if p.get("primary_role") in ("Batter", "Finisher", "Wicketkeeper-Batter", "Batting All-Rounder")),
        key=lambda p: float(p.get("batting_rating") or p.get("overall_rating") or 0),
        default=(eligible_imp[0] if eligible_imp else None),
    )

    cap = next((p for p in starters if p.get("is_captain")), None) or (
        max(starters, key=lambda p: float(p.get("overall_rating") or 0)) if starters else None
    )
    wk = max(wk_list, key=lambda p: float(p.get("overall_rating") or 0)) if wk_list else None
    bowling_plan = allocate_20_overs(starters, impact_player=bat_first_imp, include_impact_bowler=True)

    is_legal = len(violations) == 0 and len(starters) == 11
    return {
        "mode": "submitted",
        "is_legal": is_legal,
        "compliance_status": "strict_legal" if is_legal else ("insufficient_data" if not starters else "provisional_non_compliant"),
        "violated_constraints": violations,
        "eligibility_warnings": violations,
        "recommended_corrections": recommendations,
        "unknown_nationality_players": unknown_nat,
        "playing_xi": starters,
        "impact_player_options": eligible_imp[:5],
        "best_impact_player": bat_first_imp or bowl_first_imp,
        "impact_by_innings": {
            "bat_first_sub": bat_first_imp["official_name"] if bat_first_imp else None,
            "bowl_first_sub": bowl_first_imp["official_name"] if bowl_first_imp else None,
        },
        "bench": bench,
        "unavailable": [],
        "strong_excluded_players": [],
        "overseas_count": os_in_xi,
        "overseas_limit": os_limit,
        "bowling_options_count": len(bowlers_in_xi),
        "bowling_plan": bowling_plan,
        "bowling_distribution": bowling_plan["bowlers"],
        "captain": {"id": cap["id"], "name": cap["official_name"]} if cap else None,
        "wicketkeeper": {"id": wk["id"], "name": wk["official_name"]} if wk else None,
        "xi_avg_rating": round(sum(float(p.get("overall_rating") or 0) for p in starters) / max(1, len(starters)), 3),
        "solver_status": "SUBMITTED_EXACT",
        "impact_rule_note": "Evaluates the exact user-submitted XI & batting order without silently reordering players.",
    }
