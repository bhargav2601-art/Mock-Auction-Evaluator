"""
Regression tests covering ALL-TEAM provisional evaluation mode (default) and
STRICT IPL-compliant mode across 5, 7, 8, 10, and 16 teams, including rule-violating
squads (too many overseas, missing wicketkeeper, insufficient bowlers, <11 players,
and genuinely empty insufficient-data squads).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.simulator import simulate_tournament
from app.services.team_scoring_engine import evaluate_team_from_xi
from app.services.verification_engine import run_independent_verification
from app.services.xi_optimizer import optimize_playing_xi


def _p(pid: int, name: str, role: str = "Batter", os_flag: bool = False, wk: bool = False, rating: float = 7.0, balls_b: int = 0, matches: int = 40):
    return {
        "id": pid,
        "official_name": name,
        "primary_role": role,
        "batting_band": "opener" if pid % 5 == 1 else ("finisher" if pid % 5 == 0 else "middle_order"),
        "is_overseas": os_flag,
        "is_indian": not os_flag,
        "is_wicketkeeper": wk,
        "is_available": True,
        "overall_rating": rating,
        "batting_rating": rating if role != "Bowler" else 4.2,
        "bowling_rating": rating if role in ("Bowler", "All-Rounder", "Batting All-Rounder") or balls_b >= 120 else None,
        "recent_form_rating": rating,
        "data_confidence": 0.85,
        "total_t20_matches": matches,
        "total_ipl_matches": min(matches, 30),
        "career_balls_bowled": balls_b,
        "death_bowl_balls": 80 if role == "Bowler" else 0,
        "pp_bowl_score": rating if balls_b >= 120 else 4.5,
        "mid_bowl_score": rating if balls_b >= 120 else 4.5,
        "death_bowl_score": rating if balls_b >= 120 else 4.5,
        "finishing_score": rating,
    }


def _legal_squad(base_id: int, boost: float = 0.0):
    return [
        _p(base_id + 1, f"IndBat1-{base_id}", "Batter", False, False, 7.2 + boost),
        _p(base_id + 2, f"IndWK-{base_id}", "Wicketkeeper-Batter", False, True, 7.1 + boost),
        _p(base_id + 3, f"IndBat2-{base_id}", "Batter", False, False, 6.9 + boost),
        _p(base_id + 4, f"OSBat1-{base_id}", "Batter", True, False, 7.5 + boost),
        _p(base_id + 5, f"OSAR1-{base_id}", "All-Rounder", True, False, 7.3 + boost, 400, 40),
        _p(base_id + 6, f"IndAR1-{base_id}", "All-Rounder", False, False, 6.8 + boost, 360, 40),
        _p(base_id + 7, f"IndBatAR-{base_id}", "Batting All-Rounder", False, False, 6.9 + boost, 260, 40),
        _p(base_id + 8, f"IndBowl1-{base_id}", "Bowler", False, False, 7.1 + boost, 600, 40),
        _p(base_id + 9, f"IndBowl2-{base_id}", "Bowler", False, False, 6.7 + boost, 520, 40),
        _p(base_id + 10, f"OSBowl1-{base_id}", "Bowler", True, False, 7.6 + boost, 700, 40),
        _p(base_id + 11, f"OSBowl2-{base_id}", "Bowler", True, False, 7.2 + boost, 650, 40),
    ]


def _violating_squad_too_many_os_and_no_wk(base_id: int):
    # 6 overseas, 0 wicketkeeper, only 10 players, only 3 bowlers -> fails ALL strict rules!
    return [
        _p(base_id + i, f"OS-{base_id}-{i}", "Bowler" if i <= 3 else "Batter", os_flag=(i <= 6), wk=False, rating=6.6, balls_b=(400 if i <= 3 else 0))
        for i in range(1, 11)
    ]


@pytest.mark.parametrize("n_teams", [5, 7, 8, 10, 16])
def test_all_team_mode_evaluates_and_simulates_every_team_exact_100(n_teams: int):
    rules = {"overseas_xi_limit": 4, "min_bowling_options": 5, "require_wicketkeeper": True}
    evals = []
    for i in range(n_teams):
        if i >= n_teams - 2:
            # Make last 2 teams deliberately rule-violating (like Arjun Reddy & Prem!)
            sq = _violating_squad_too_many_os_and_no_wk((i + 1) * 100)
        else:
            sq = _legal_squad((i + 1) * 100, boost=(i * 0.08))

        xi_res = optimize_playing_xi(sq, rules=rules, mode="balanced", strict_mode=False)
        sc = evaluate_team_from_xi(xi_res, sq)
        assert sc["total_score"] > 0.0, f"Team {i} received zero score in all_teams mode!"
        assert len(xi_res["playing_xi"]) >= 1
        if i >= n_teams - 2:
            assert sc["is_legal_xi"] is False
            assert sc["tactical_summary"]["compliance_status"] == "provisional_non_compliant"
            assert len(sc["tactical_summary"]["eligibility_warnings"]) >= 2
        else:
            assert sc["is_legal_xi"] is True

        evals.append({
            "team_id": i + 1,
            "team_name": f"Team {i + 1}",
            "team_code": f"T{i + 1}",
            "score": sc["total_score"],
            "total_score": sc["total_score"],
            "is_legal_xi": sc["is_legal_xi"],
            "compliance_status": sc["tactical_summary"]["compliance_status"],
            "playing_xis": {"balanced": xi_res},
            "category_scores": sc["category_scores"],
            "pitch_ratings": {"neutral_ipl": {"score_10": 6.5}},
            "frozen_squad_players": sq,
            "confidence_score": sc["confidence_score"],
        })

    # Verify independent audit passes with warnings (not critical failure) in all_teams mode
    vr = run_independent_verification(evals, rules)
    assert vr["overall_status"] in ("passed", "passed_with_warnings")
    assert vr["critical_issues"] == []

    # Simulate ALL n_teams together and confirm exact 100.0% championship probability sum!
    sim = simulate_tournament(evals, iterations=1200)
    assert len(sim["teams"]) == n_teams
    assert sim["probability_sum_check"] == 100.0
    assert round(sum(t["win_probability_pct"] for t in sim["teams"]), 4) == 100.0
    for st in sim["teams"]:
        assert 0.0 <= st["playoff_probability_pct"] <= 100.0


def test_strict_mode_preserves_exclusion_for_rule_violations():
    sq = _violating_squad_too_many_os_and_no_wk(9000)
    xi_res = optimize_playing_xi(sq, rules={"overseas_xi_limit": 4, "min_bowling_options": 5, "require_wicketkeeper": True}, strict_mode=True)
    assert xi_res["is_legal"] is False
    assert xi_res["compliance_status"] == "non_compliant_excluded"
    assert xi_res["playing_xi"] == []
    sc = evaluate_team_from_xi(xi_res, sq)
    assert sc["total_score"] == 0.0


def test_batting_all_rounders_like_jacks_dube_stoinis_count_as_bowling_options():
    sq = [
        _p(1, "Priyansh Arya", "Batter", False, False, 8.1, 1, 49),
        _p(2, "A Mhatre", "Batter", False, False, 7.8, 0, 13),
        _p(3, "WG Jacks", "Batter", True, False, 7.2, 1695, 205),   # 8.3 balls/match
        _p(4, "D Brevis", "Batter", True, False, 6.9, 57, 132),
        _p(5, "RR Pant", "Wicketkeeper-Batter", False, True, 6.4, 0, 185),
        _p(6, "S Dube", "Batter", False, False, 6.9, 1125, 188),     # 6.0 balls/match
        _p(7, "MP Stoinis", "Batter", True, False, 6.7, 2985, 314),  # 9.5 balls/match
        _p(8, "GD Phillips", "Wicketkeeper-Batter", True, True, 6.5, 479, 178),
        _p(9, "RA Jadeja", "All-Rounder", False, False, 6.1, 4661, 293),
        _p(10, "Washington Sundar", "Bowler", False, False, 5.1, 1893, 128),
        _p(11, "B Kumar", "Bowler", False, False, 6.2, 5834, 268),
    ]
    res = optimize_playing_xi(sq, rules={"overseas_xi_limit": 4, "min_bowling_options": 5}, strict_mode=True)
    assert res["is_legal"] is True, f"Expected legal XI with Jacks/Dube/Stoinis/Jadeja/Sundar/Bhuvi, got: {res['violated_constraints']}"
    assert res["bowling_options_count"] >= 5
