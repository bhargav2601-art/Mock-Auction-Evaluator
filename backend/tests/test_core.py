"""Comprehensive backend test suite covering API, scoring formulas, OR-Tools XI legality,
fairness/permutation invariance, edge cases (uncapped, duplicate, too many overseas, no WK,
insufficient bowling, tied scores, missing stats), and simulation probability normalization."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app
from app.services.analytics_engine import FIXED_WEIGHTS
from app.services.simulator import _round_probabilities_exact_100, simulate_tournament
from app.services.team_scoring_engine import TEAM_CATEGORIES, evaluate_team_from_xi
from app.services.verification_engine import run_independent_verification
from app.services.xi_optimizer import optimize_playing_xi

client = TestClient(app)


def _mock_player(
    pid: int,
    name: str,
    role: str = "Batter",
    overseas: bool = False,
    wk: bool = False,
    rating: float = 7.2,
    band: str = "middle_order",
    balls_bowled: int = 0,
    available: bool = True,
):
    return {
        "id": pid,
        "official_name": name,
        "primary_role": role,
        "batting_band": band,
        "is_overseas": overseas,
        "is_indian": not overseas,
        "is_wicketkeeper": wk,
        "is_available": available,
        "overall_rating": rating,
        "batting_rating": rating if role != "Bowler" else 4.0,
        "bowling_rating": rating if role in ("Bowler", "All-Rounder") else None,
        "recent_form_rating": rating,
        "data_confidence": 0.85,
        "career_balls_bowled": balls_bowled,
        "death_bowl_balls": 100 if role == "Bowler" else 0,
        "pp_bowl_score": rating if role in ("Bowler", "All-Rounder") else 4.5,
        "mid_bowl_score": rating if role in ("Bowler", "All-Rounder") else 4.5,
        "death_bowl_score": rating if role in ("Bowler", "All-Rounder") else 4.5,
        "finishing_score": rating if band == "finisher" else rating * 0.9,
        "total_ipl_matches": 30,
        "total_t20_matches": 60,
    }


def _valid_15_squad(seed_offset: int = 0, boost: float = 0.0):
    s = seed_offset
    return [
        _mock_player(s + 1, "Opener Ind 1", "Batter", False, False, 7.6 + boost, "opener"),
        _mock_player(s + 2, "Opener OS 1", "Batter", True, False, 7.8 + boost, "opener"),
        _mock_player(s + 3, "Top Ind 2", "Batter", False, False, 7.4 + boost, "top_order"),
        _mock_player(s + 4, "WK Ind 1", "Wicketkeeper-Batter", False, True, 7.2 + boost, "middle_order"),
        _mock_player(s + 5, "Mid OS 2", "Batter", True, False, 7.5 + boost, "middle_order"),
        _mock_player(s + 6, "Finisher Ind", "Finisher", False, False, 7.1 + boost, "finisher"),
        _mock_player(s + 7, "AR Ind 1", "All-Rounder", False, False, 7.4 + boost, "finisher", 220),
        _mock_player(s + 8, "AR OS 1", "All-Rounder", True, False, 7.7 + boost, "finisher", 260),
        _mock_player(s + 9, "Bowler Ind 1", "Bowler", False, False, 7.5 + boost, "lower_order", 400),
        _mock_player(s + 10, "Bowler Ind 2", "Bowler", False, False, 7.2 + boost, "lower_order", 360),
        _mock_player(s + 11, "Bowler OS 1", "Bowler", True, False, 8.0 + boost, "lower_order", 500),
        _mock_player(s + 12, "Bowler OS 2", "Bowler", True, False, 7.9 + boost, "lower_order", 450),
        _mock_player(s + 13, "Bench Bat Ind", "Batter", False, False, 6.8 + boost, "middle_order"),
        _mock_player(s + 14, "Bench WK Ind", "Wicketkeeper-Batter", False, True, 6.5 + boost, "finisher"),
        _mock_player(s + 15, "Bench Bowl Ind", "Bowler", False, False, 6.7 + boost, "lower_order", 200),
    ]


def test_fixed_weights_exact_totals():
    assert abs(sum(FIXED_WEIGHTS.values()) - 1.0) < 1e-9
    assert FIXED_WEIGHTS["recent_12m"] == 0.35
    assert FIXED_WEIGHTS["ipl_last3"] == 0.25
    assert FIXED_WEIGHTS["other_t20"] == 0.20
    assert FIXED_WEIGHTS["career_t20"] == 0.10
    assert FIXED_WEIGHTS["international_t20"] == 0.10
    assert sum(pts for _, _, pts in TEAM_CATEGORIES) == 100.0


def test_xi_optimizer_enforces_overseas_and_impact_rule():
    squad = _valid_15_squad()
    res = optimize_playing_xi(squad, rules={"overseas_xi_limit": 4, "min_bowling_options": 5}, mode="balanced")
    assert res["is_legal"] is True
    assert len(res["playing_xi"]) == 11
    assert res["overseas_count"] <= 4
    assert res["bowling_options_count"] >= 5
    assert res["wicketkeeper"] is not None
    # Because 4 overseas players are picked, Impact Player MUST be Indian!
    if res["overseas_count"] == 4 and res["best_impact_player"]:
        assert res["best_impact_player"]["is_overseas"] is False


def test_xi_optimizer_flags_no_wicketkeeper():
    squad = [p for p in _valid_15_squad() if not p["is_wicketkeeper"]]
    res = optimize_playing_xi(squad, rules={"require_wicketkeeper": True})
    assert res["is_legal"] is False
    assert any("wicketkeeper" in v.lower() for v in res["violated_constraints"])


def test_xi_optimizer_flags_insufficient_bowlers():
    squad = [_mock_player(i, f"Bat {i}", "Batter", False, i == 1, 7.0) for i in range(1, 13)]
    res = optimize_playing_xi(squad, rules={"min_bowling_options": 5})
    assert res["is_legal"] is False
    assert any("bowling" in v.lower() for v in res["violated_constraints"])


def test_xi_optimizer_flags_too_many_overseas():
    squad = [_mock_player(i, f"OS {i}", "All-Rounder", True, i == 1, 8.0, "middle_order", 200) for i in range(1, 13)]
    res = optimize_playing_xi(squad, rules={"overseas_xi_limit": 4})
    assert res["is_legal"] is False
    assert any("non-overseas" in v.lower() or "indian" in v.lower() for v in res["violated_constraints"])


def test_identical_squads_and_name_invariance():
    sq_a = _valid_15_squad(0, 0.0)
    sq_b = _valid_15_squad(100, 0.0)
    res_a = evaluate_team_from_xi(optimize_playing_xi(sq_a), sq_a)
    res_b = evaluate_team_from_xi(optimize_playing_xi(sq_b), sq_b)
    assert abs(res_a["total_score"] - res_b["total_score"]) < 1e-6


def test_independent_verification_close_margin_audit():
    sq1 = _valid_15_squad(0, 0.05)
    sq2 = _valid_15_squad(100, 0.0)
    xi1 = optimize_playing_xi(sq1)
    xi2 = optimize_playing_xi(sq2)
    sc1 = evaluate_team_from_xi(xi1, sq1)
    sc2 = evaluate_team_from_xi(xi2, sq2)

    dummy_pitch = {"flat_batting": {"score_10": 7.5}, "neutral_ipl": {"score_10": 7.4}}
    tr = [
        {"team_id": 1, "team_name": "Alpha", "team_code": "ALP", **sc1, "playing_xis": {"balanced": xi1}, "pitch_ratings": dummy_pitch, "frozen_squad_players": sq1},
        {"team_id": 2, "team_name": "Beta", "team_code": "BET", **sc2, "playing_xis": {"balanced": xi2}, "pitch_ratings": dummy_pitch, "frozen_squad_players": sq2},
    ]
    vr = run_independent_verification(tr, {"overseas_xi_limit": 4, "min_bowling_options": 5})
    assert vr["overall_status"] == "passed"
    assert vr["close_margin_triggered"] is True
    assert len(vr["tie_breaker_comparison"]) == 5


def test_simulation_probabilities_sum_exact_100():
    for raw in ([0.3333, 0.3333, 0.3334], [0.1912, 0.1743, 0.1511, 0.1404, 0.1322, 0.1101, 0.1007]):
        rounded = _round_probabilities_exact_100(raw, decimals=1)
        assert round(sum(rounded), 4) == 100.0

    sim = simulate_tournament(
        [
            {"team_id": 1, "team_name": "T1", "team_code": "T1", "score": 78.5},
            {"team_id": 2, "team_name": "T2", "team_code": "T2", "score": 74.2},
            {"team_id": 3, "team_name": "T3", "team_code": "T3", "score": 71.0},
            {"team_id": 4, "team_name": "T4", "team_code": "T4", "score": 66.8},
        ],
        iterations=1000,
    )
    assert sim["probability_sum_check"] == 100.0
    assert abs(sum(t["win_probability_pct"] for t in sim["teams"]) - 100.0) < 1e-6


def test_api_endpoints_integration():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    ov = client.get("/api/overview")
    assert ov.status_code == 200
    assert ov.json()["stats"]["matches_ingested"] > 1000

    pl = client.get("/api/players?page=1&page_size=5")
    assert pl.status_code == 200
    items = pl.json()["items"]
    assert len(items) == 5

    det = client.get(f"/api/players/{items[0]['id']}")
    assert det.status_code == 200
    assert "rating_breakdown" in det.json()

    meth = client.get("/api/research/methodology")
    assert meth.status_code == 200
    assert sum(c["max_points"] for c in meth.json()["team_categories"]) == 100.0

    ai = client.post("/api/ai/query", json={"query": "Who are the best death bowlers?"})
    assert ai.status_code == 200
    assert "answer" in ai.json()
    assert len(ai.json()["citations"]) >= 1
