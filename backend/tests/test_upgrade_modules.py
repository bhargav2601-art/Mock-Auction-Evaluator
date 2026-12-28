"""
Comprehensive unit tests for all upgraded modules:
  - Fielding normalization & missing dropped catches honesty
  - Captaincy min sample-size guard & confounding warning
  - LHB/RHB batting combination non-bias & coverage guard
  - Pace-vs-spin min sample (30 balls) guard & split calculation
  - Non-T20 supporting evidence isolation from IPL-SI-v1.0
  - 4-state missing-data taxonomy
  - Provider registry freshness honesty (never fakes 'live')
  - Independent supplementary verification engine
  - Original IPL-SI-v1.0 100-point rubric invariance
"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.data_providers import (
    CricbuzzUrlProvider,
    CricketDataApiProvider,
    CricsheetLocalProvider,
    ESPNcricinfoProvider,
    OfficialBoardProvider,
)
from app.services.data_quality import classify_missing_stat_state
from app.services.supplementary_analytics import (
    SCORING_VERSIONS,
    _summarize_split,
    analyze_lhb_rhb_combination,
    analyze_non_t20_evidence,
    analyze_player_captaincy,
    analyze_player_fielding,
)
from app.services.team_scoring_engine import TEAM_CATEGORIES
from app.services.verification_engine import verify_supplementary_bundle


def test_original_v1_rubric_preserved_unchanged():
    expected = [
        ("top_order_batting", 10.0),
        ("middle_order_batting", 10.0),
        ("finishing_ability", 10.0),
        ("powerplay_bowling", 10.0),
        ("middle_overs_bowling", 10.0),
        ("death_bowling", 15.0),
        ("all_rounders", 10.0),
        ("recent_t20_form", 10.0),
        ("team_balance_flexibility", 10.0),
        ("bench_impact_player", 5.0),
    ]
    assert [(k, pts) for k, _, pts in TEAM_CATEGORIES] == expected
    assert sum(pts for _, _, pts in TEAM_CATEGORIES) == 100.0
    assert SCORING_VERSIONS["IPL-SI-v1.0"]["includes_supplementary"] is False
    assert SCORING_VERSIONS["IPL-SI-v2.0-extended"]["includes_supplementary"] is True


def test_four_state_missing_data_taxonomy():
    assert classify_missing_stat_state(False, None, None) == "player_not_found"
    assert classify_missing_stat_state(True, 10, None, applicable=False) == "not_applicable"
    assert classify_missing_stat_state(True, 0, None) == "no_recorded_matches"
    assert classify_missing_stat_state(True, 25, None) == "data_unavailable"
    assert classify_missing_stat_state(True, 25, 134.5) == "available"


def test_fielding_normalization_and_missing_dropped_catches():
    # Missing fielding row -> not assumed average
    empty = analyze_player_fielding(None, player_exists=True)
    assert empty["status"] == "no_recorded_matches"
    assert empty["fielding_rating_10"] is None
    assert empty["dropped_catches"] is None

    # Low sample (< 10 matches) -> raw counts shown, rating withheld
    low = SimpleNamespace(
        matches_fielded=5, catches=4, caught_and_bowled=0,
        run_outs_direct=1, run_outs_assisted=0, stumpings=0,
        dropped_catches=None, catch_success_rate=None,
        source_code="cricsheet_ball_by_ball", cutoff_date=None,
    )
    res_low = analyze_player_fielding(low)
    assert res_low["status"] == "low_sample"
    assert res_low["fielding_rating_10"] is None

    # Verified sample (>= 10 matches) -> normalized per match, dropped_catches stays NULL
    good = SimpleNamespace(
        matches_fielded=100, catches=65, caught_and_bowled=2,
        run_outs_direct=8, run_outs_assisted=10, stumpings=0,
        dropped_catches=None, catch_success_rate=None,
        source_code="cricsheet_ball_by_ball", cutoff_date="2026-12-21",
    )
    res_good = analyze_player_fielding(good)
    assert res_good["status"] == "verified"
    assert res_good["catches_per_match"] == 0.65
    assert res_good["run_outs_per_match"] == 0.18
    assert res_good["dropped_catches"] is None
    assert res_good["dropped_catches_status"] == "data_unavailable"
    assert 2.0 <= res_good["fielding_rating_10"] <= 9.8


def test_captaincy_min_sample_and_confounding_warning():
    none_res = analyze_player_captaincy([])
    assert none_res["status"] == "data_unavailable"
    assert none_res["captaincy_rating_10"] is None

    low_cap = [SimpleNamespace(
        matches_captained=5, wins=4, losses=1, no_results=0,
        knockout_matches=0, knockout_wins=0, chase_matches=2, chase_wins=2,
        defend_matches=3, defend_wins=2, tactical_notes=None, source_code="test",
    )]
    res_low = analyze_player_captaincy(low_cap)
    assert res_low["status"] == "low_sample"
    assert res_low["captaincy_rating_10"] is None

    full_cap = [SimpleNamespace(
        matches_captained=50, wins=32, losses=18, no_results=0,
        knockout_matches=6, knockout_wins=4, chase_matches=25, chase_wins=17,
        defend_matches=25, defend_wins=15, tactical_notes="Proactive matchups", source_code="verified",
    )]
    res_full = analyze_player_captaincy(full_cap)
    assert res_full["status"] == "verified"
    assert res_full["win_pct"] == 64.0
    assert "team strength" in res_full["confounding_warning"].lower()


def test_lhb_rhb_balance_does_not_naively_reward_all_lhb():
    # Missing batting_hand -> data_unavailable, NO fabricated score!
    missing = [{"official_name": f"P{i}", "batting_hand": None} for i in range(11)]
    r_miss = analyze_lhb_rhb_combination(missing)
    assert r_miss["status"] == "data_unavailable"
    assert r_miss["combo_score_10"] is None

    # Balanced alternating order MUST beat 7-LHB monotonous order!
    balanced = [{"batting_hand": ("LHB" if i % 2 == 1 else "RHB")} for i in range(11)]
    all_lhb = [{"batting_hand": "LHB"} for _ in range(11)]
    r_bal = analyze_lhb_rhb_combination(balanced)
    r_lhb = analyze_lhb_rhb_combination(all_lhb)
    assert r_bal["status"] == "verified" and r_lhb["status"] == "verified"
    assert r_bal["combo_score_10"] > r_lhb["combo_score_10"]


def test_pace_spin_min_sample_size_guard():
    small = _summarize_split(runs=35, balls=20, dismissals=1, fours=3, sixes=2)
    assert small["status"] == "insufficient_sample"
    assert small["label"] == "insufficient_sample"

    strong = _summarize_split(runs=180, balls=110, dismissals=4, fours=18, sixes=8)
    assert strong["status"] == "verified"
    assert strong["label"] == "strong"

    vuln = _summarize_split(runs=60, balls=60, dismissals=5, fours=4, sixes=0)
    assert vuln["status"] == "verified"
    assert vuln["label"] == "vulnerable"


def test_non_t20_supporting_evidence_isolated_from_t20_scores():
    empty = analyze_non_t20_evidence([])
    assert empty["used_in_t20_rating"] is False
    assert empty["status"] == "data_unavailable"

    rec = [SimpleNamespace(
        format_type="FC_RANJI", competition_name="Ranji Trophy", season="2025-26",
        matches=7, innings=12, runs=640, bat_avg=58.18, bat_sr=62.5,
        fifties=3, hundreds=2, wickets=0, bowl_avg=None, bowl_econ=None,
        source_code="verified_domestic", source_url="https://www.bcci.tv/",
    )]
    res = analyze_non_t20_evidence(rec)
    assert res["status"] == "verified"
    assert res["used_in_t20_rating"] is False
    assert "FC_RANJI" in res["formats"]


def test_provider_url_parser_and_verification_guard():
    cb = CricbuzzUrlProvider()
    parsed = cb.parse_profile_url("https://www.cricbuzz.com/profiles/1413/virat-kohli")
    assert parsed is not None and parsed["external_id"] == "1413"
    assert cb.parse_profile_url("https://example.com/fake") is None

    # Verification catches fabricated low-sample labels!
    bad_bundle = [{
        "team_name": "BadTeam",
        "fielding": {"players": [{"player_name": "X", "matches_fielded": 3, "fielding_rating_10": 8.0, "dropped_catches": None, "dropped_catches_status": "data_unavailable"}]},
        "captaincy": {"candidates": [{"player_name": "Y", "matches_captained": 4, "captaincy_rating_10": 7.5}]},
        "lhb_rhb": {"status": "data_unavailable", "combo_score_10": 6.5},
        "pace_vs_spin": {"players": [{"player_name": "Z", "vs_pace": {"balls": 12, "label": "strong"}, "vs_spin": {"balls": 5, "label": "vulnerable"}}]},
        "domestic_non_t20": {"mixed_into_t20_score": True},
    }]
    vr_bad = verify_supplementary_bundle(bad_bundle)
    assert vr_bad["overall_status"] == "failed"
    assert len(vr_bad["issues"]) == 6

    good_bundle = [{
        "team_name": "GoodTeam",
        "fielding": {"players": [{"player_name": "X", "matches_fielded": 3, "fielding_rating_10": None, "dropped_catches": None, "dropped_catches_status": "data_unavailable"}]},
        "captaincy": {"candidates": [{"player_name": "Y", "matches_captained": 4, "captaincy_rating_10": None}]},
        "lhb_rhb": {"status": "data_unavailable", "combo_score_10": None},
        "pace_vs_spin": {"players": [{"player_name": "Z", "vs_pace": {"balls": 12, "label": "insufficient_sample"}, "vs_spin": {"balls": 5, "label": "insufficient_sample"}}]},
        "domestic_non_t20": {"mixed_into_t20_score": False},
    }]
    vr_good = verify_supplementary_bundle(good_bundle)
    assert vr_good["overall_status"] == "passed"
    assert vr_good["issues"] == []
