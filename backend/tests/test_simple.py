import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_simple_parse_3_teams_and_speed():
    t0 = time.perf_counter()
    r = client.post("/api/simple/parse", json={
        "teams": [
            {
                "team_name": "Bhargav",
                "players_text": "1. Abhishek Sharma\n2. Finn Allen\n3. Ishan Kishan (WK)\n4. Suryakumar Yadav (C)",
                "impact_text": "Shivam Dube, Yuzvendra Chahal",
            },
            {
                "team_name": "Chinmay",
                "players_text": "Phil Salt, Virat Kohli (C), Rajat Patidar, GLENN PHILIPS, WASHIGTON",
                "impact_text": "",
            },
        ]
    })
    elapsed = time.perf_counter() - t0
    assert r.status_code == 200
    data = r.json()
    assert data["summary"]["teams_count"] == 2
    assert data["summary"]["total_entries"] == 11
    assert data["summary"]["unrecognized"] == 0
    assert elapsed < 3.0, f"Parse too slow over 19k players: {elapsed:.2f}s"

    # Check abbreviated single-word WASHIGTON stays ambiguous for confirmation
    all_p = [p for t in data["teams"] for p in t["players"]]
    wash = next(p for p in all_p if "WASHIGTON" in p["raw_input"])
    assert wash["resolution_status"] == "ambiguous"
    assert len(wash["candidates"]) >= 1


def test_simple_cricbuzz_url_validation():
    bad = client.post("/api/simple/cricbuzz-lookup", json={"url": "https://example.com/not-cricbuzz"})
    assert bad.status_code == 400

    # Valid Cricbuzz URL referencing an existing verified player links cleanly (zero fabrication!)
    ok = client.post("/api/simple/cricbuzz-lookup", json={"url": "https://www.cricbuzz.com/profiles/1413/virat-kohli"})
    assert ok.status_code == 200
    assert ok.json()["status"] == "linked_existing"
    assert ok.json()["player"]["official_name"] == "V Kohli"


def test_players_db_expanded_over_19000():
    r = client.get("/api/players?page=1&page_size=5&min_matches=0")
    assert r.status_code == 200
    assert r.json()["total"] >= 19000
