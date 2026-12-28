"""
Realistic 20-Over Phase-by-Phase Bowling Allocation Optimizer.

Enforces strict T20 cricket rules:
  - Powerplay (overs 1-6):  exactly 6 overs
  - Middle    (overs 7-15): exactly 9 overs
  - Death     (overs 16-20): exactly 5 overs
  - Total allocated:        exactly 20 overs (when >= 5 bowling options exist; otherwise explicit shortfall!)
  - Maximum 4 overs per bowler across the entire innings
  - Realistic phase workload caps (specialist bowlers up to 4; part-timers/batting ARs capped <= 2 by default)
  - Optional Impact Player specialist bowler swap contribution

Computes ACTUAL projected bowling effectiveness weighted by allocated overs in each phase,
eliminating V1's naive top-3 average that could double-count one bowler across 12 overs.
"""
from __future__ import annotations

from typing import Any, Optional


def _norm_rating(val: Optional[float], fallback: float = 4.2) -> float:
    v = float(val) if val is not None else fallback
    return max(0.0, min(1.0, (v - 2.2) / 7.2))


def _is_specialist_bowler(p: dict[str, Any]) -> bool:
    return p.get("primary_role") == "Bowler"


def _is_all_rounder_bowler(p: dict[str, Any]) -> bool:
    return p.get("primary_role") in ("All-Rounder", "Batting All-Rounder")


def _max_overs_for_player(p: dict[str, Any], force_full: bool = False) -> int:
    matches = max(1, int(p.get("total_t20_matches") or 1))
    bb = float(p.get("career_balls_bowled") or 0)
    bpm = bb / matches
    role = p.get("primary_role") or ""
    if role == "Bowler" or (role == "All-Rounder" and bpm >= 12.0):
        return 4
    if role == "All-Rounder" or (role == "Batting All-Rounder" and bpm >= 8.0) or bpm >= 10.0:
        return 4 if force_full else 3
    if role == "Batting All-Rounder" or (bpm >= 4.5 and bb >= 60):
        return 4 if force_full else 2
    if bpm >= 2.0 and bb >= 36:
        return 2 if force_full else 1
    return 0


def _phase_scores(p: dict[str, Any]) -> dict[str, float]:
    base_b = float(p.get("bowling_rating") or 4.5)
    return {
        "pp": float(p.get("pp_bowl_score") if p.get("pp_bowl_score") is not None else base_b),
        "mid": float(p.get("mid_bowl_score") if p.get("mid_bowl_score") is not None else base_b),
        "death": float(p.get("death_bowl_score") if p.get("death_bowl_score") is not None else base_b * 0.92),
    }


def allocate_20_overs(
    xi_players: list[dict[str, Any]],
    impact_player: Optional[dict[str, Any]] = None,
    include_impact_bowler: bool = True,
) -> dict[str, Any]:
    """
    Build a deterministic, greedy-optimal 20-over phase plan:
      - Assign Death (5 ov), Powerplay (6 ov), and Middle (9 ov) sequentially by highest
        phase effectiveness while respecting per-bowler total cap (<= 4) and phase caps
        (PP <= 3, Death <= 2, Middle <= 4) so plans match real IPL cricket strategy!
    """
    pool = [dict(p) for p in xi_players if p]
    impact_used = None
    if include_impact_bowler and impact_player and impact_player.get("primary_role") in ("Bowler", "All-Rounder"):
        if all(p.get("id") != impact_player.get("id") for p in pool):
            imp_copy = dict(impact_player)
            imp_copy["_is_impact_sub"] = True
            pool.append(imp_copy)
            impact_used = impact_player.get("official_name")

    candidates = []
    for p in pool:
        cap = _max_overs_for_player(p, force_full=False)
        if cap > 0:
            candidates.append({
                "player": p,
                "cap": cap,
                "scores": _phase_scores(p),
                "pp": 0,
                "mid": 0,
                "death": 0,
                "total": 0,
            })

    # If total natural cap < 20 (short bowling squad), relax workload caps up to legal max 4
    if sum(c["cap"] for c in candidates) < 20:
        for p in pool:
            pid = p.get("id")
            existing = next((c for c in candidates if c["player"].get("id") == pid), None)
            new_cap = _max_overs_for_player(p, force_full=True)
            if existing:
                existing["cap"] = max(existing["cap"], new_cap)
            elif new_cap > 0:
                candidates.append({
                    "player": p,
                    "cap": new_cap,
                    "scores": _phase_scores(p),
                    "pp": 0,
                    "mid": 0,
                    "death": 0,
                    "total": 0,
                })

    phase_targets = [("death", 5, 2), ("pp", 6, 3), ("mid", 9, 4)]  # (key, overs_needed, max_per_bowler_in_phase)
    # Assign 1 over at a time in priority order (Death -> PP -> Middle) for realistic spell distribution
    for pkey, needed, max_in_phase in phase_targets:
        for _ in range(needed):
            eligible = [
                c for c in candidates
                if c["total"] < min(4, c["cap"]) and c[pkey] < max_in_phase
            ]
            if not eligible:
                # Fallback: allow any bowler under total cap 4 even if exceeding soft phase cap
                eligible = [c for c in candidates if c["total"] < min(4, c["cap"])]
            if not eligible:
                break
            # Slight tie-break: prefer bowlers who have thrown fewer overs in this phase for realistic alternation
            # (e.g. 2 death specialists split 2+2 or 3+2 rather than 1 guy throwing 4 straight)
            def _pick_key(c: dict[str, Any]) -> tuple[float, int, float, int]:
                role_bonus = 0.25 if _is_specialist_bowler(c["player"]) else (0.10 if _is_all_rounder_bowler(c["player"]) else 0.0)
                return (
                    round(c["scores"][pkey] + role_bonus, 6),
                    -c[pkey],
                    round(float(c["player"].get("bowling_rating") or 4.0), 4),
                    -(int(c["player"].get("id") or 0)),
                )
            best = max(eligible, key=_pick_key)
            best[pkey] += 1
            best["total"] += 1

    # Compute actual over-weighted phase effectiveness (0..10 scale!)
    def _phase_eff(pkey: str, target: int) -> tuple[float, int]:
        filled = sum(c[pkey] for c in candidates)
        if filled == 0:
            return 2.5, 0
        wsum = sum(c[pkey] * c["scores"][pkey] for c in candidates)
        # Missing overs in a phase are penalized with replacement-level emergency bowling (2.8/10)
        unfilled = max(0, target - filled)
        eff = (wsum + unfilled * 2.8) / target
        return round(max(2.0, min(9.8, eff)), 3), filled

    pp_eff, pp_ov = _phase_eff("pp", 6)
    mid_eff, mid_ov = _phase_eff("mid", 9)
    death_eff, death_ov = _phase_eff("death", 5)
    total_allocated = pp_ov + mid_ov + death_ov

    bowler_plan = [
        {
            "player_id": c["player"].get("id"),
            "name": c["player"].get("official_name"),
            "role": c["player"].get("primary_role"),
            "is_impact_sub": bool(c["player"].get("_is_impact_sub")),
            "pp_overs": c["pp"],
            "mid_overs": c["mid"],
            "death_overs": c["death"],
            "total_overs": c["total"],
            "max_allowed": min(4, c["cap"]),
            "pp_score": round(c["scores"]["pp"], 2),
            "mid_score": round(c["scores"]["mid"], 2),
            "death_score": round(c["scores"]["death"], 2),
        }
        for c in candidates
        if c["total"] > 0
    ]
    bowler_plan.sort(key=lambda b: (-b["total_overs"], -b["death_overs"], -b["pp_overs"], b["name"] or ""))

    warnings = []
    if total_allocated < 20:
        warnings.append(f"Only {total_allocated}/20 overs covered by genuine/part-time bowlers ({20 - total_allocated} emergency over(s) unallocated).")
    for b in bowler_plan:
        if b["total_overs"] > 4:
            warnings.append(f"{b['name']} exceeds legal 4-over cap ({b['total_overs']} overs).")

    # Enforce strict cap invariant check flag
    is_valid_plan = (total_allocated == 20 and all(b["total_overs"] <= 4 for b in bowler_plan))

    return {
        "is_valid_plan": is_valid_plan,
        "total_overs_allocated": total_allocated,
        "shortfall_overs": max(0, 20 - total_allocated),
        "phase_totals": {"powerplay": pp_ov, "middle": mid_ov, "death": death_ov},
        "phase_effectiveness_10": {"powerplay": pp_eff, "middle": mid_eff, "death": death_eff},
        "phase_effectiveness_unit": {
            "powerplay": round(_norm_rating(pp_eff), 4),
            "middle": round(_norm_rating(mid_eff), 4),
            "death": round(_norm_rating(death_eff), 4),
        },
        "impact_bowler_included": impact_used,
        "bowlers": bowler_plan,
        "warnings": warnings,
    }
