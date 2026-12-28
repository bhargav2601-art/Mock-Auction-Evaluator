"""
Comprehensive regression tests for the WhatsApp Squad Import & Instant Comparative Evaluation engine.
NOTE: This uses a clearly labeled synthetic 5-team (62-entry) test fixture containing
Darshan, Akash, Bhargav, Afnaan, and Chinmay with WhatsApp timestamps, typos, abbreviations,
(C)/(WK) markers, and batting/bowling Impact Players — ready to be replaced by any real pasted chat.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

FIVE_TEAM_FIXTURE = """
[28/12/26, 10:01:12 AM] Darshan: Team Darshan
1. Rohit Sharma
2. Yashasvi Jaiswal
3. SHREYAS JYER (C)
4. Suryakumar Yadav
5. Rishabh Pant (WK)
6. Hardik Pandya
7. Axar Patel
8. Mitchell Starc
9. Jasprit Bumrah
10. Kuldeep Yadav
11. Arshdeep Singh
Impact Players:
Bat Impact: Shivam Dube
Bowl Impact: Yuzvendra Chahal

28/12/2026, 10:04 - Akash: *Akash XI*
1. Virat Kohli (C)
2. Phil Salt (WK)
3. Rajat Patidar
4. GLENN PHILIPS
5. Tilak Varma
6. Rinku Singh
7. Ravindra Jadeja
8. WASHIGTON
9. Trent Boult
10. SIRAJ
11. Varun Chakravarthy
Impact: Sai Sudharsan (Bat)

[28/12/26, 10:08:45 AM] Bhargav: Bhargav's Squad
1. Shubman Gill (C)
2. Travis Head
3. Abhishek Sharma
4. Heinrich Klaasen (WK)
5. Nitish Kumar Reddy
6. ROMARJO SHEPHERD
7. Andre Russell
8. Rashid Khan
9. Pat Cummins
10. Bhuvneshwar Kumar
11. Ravi Bishnoi
IMP (BAT): Shashank Singh
IMP (BOWL): Harshit Rana

10:12 am - Afnaan: Afnaan's Playing XI
1. Sanju Samson (C) (WK)
2. Jos Buttler
3. Sai Sudharsan
4. KL Rahul
5. Riyan Parag
6. Shimron Hetmyer
7. Sunil Narine
8. Kagiso Rabada
9. Josh Hazlewood
10. Mohammed Shami
11. Avesh Khan
Impact Sub: Dhruv Jurel

Chinmay's Team:
1. Ruturaj Gaikwad (C)
2. Prabhsimran Singh
3. Dewald Brevis
4. JITESH SHARAM (WK)
5. Nicholas Pooran
6. David Miller
7. Marcus Stoinis
8. Noor Ahmad
9. Matheesha Pathirana
10. Khaleel Ahmed
11. Tushar Deshpande
Impact (Bat): Ramandeep Singh
"""


def test_whatsapp_parse_five_teams_62_entries():
    r = client.post("/api/whatsapp/parse", json={"raw_chat": FIVE_TEAM_FIXTURE})
    assert r.status_code == 200
    data = r.json()
    assert data["summary"]["teams_count"] == 5
    assert data["summary"]["total_entries"] == 62
    assert data["summary"]["unrecognized"] == 0

    teams = data["teams"]
    owners = {t["owner_name"].lower() for t in teams}
    assert any("darshan" in o for o in owners)
    assert any("akash" in o for o in owners)
    assert any("bhargav" in o for o in owners)
    assert any("afnaan" in o for o in owners)
    assert any("chinmay" in o for o in owners)

    # Check batting order preserved 1..11 for every team
    for t in teams:
        orders = [p["batting_order"] for p in t["players"] if not p["is_impact"]]
        assert orders == list(range(1, 12)), f"Team {t['owner_name']} batting order mismatch: {orders}"
        assert t["captain_count"] >= 1
        assert t["wicketkeeper_count"] >= 1
        assert t["impact_count"] >= 1

    # Check specific typo resolutions & ambiguity safety
    all_entries = [p for t in teams for p in t["players"]]
    def _find(substr: str):
        return next(p for p in all_entries if substr.lower() in p["raw_input"].lower())

    iyer = _find("SHREYAS JYER")
    assert iyer["matched_player"] is not None
    assert "iyer" in iyer["matched_player"]["official_name"].lower()

    shep = _find("ROMARJO SHEPHERD")
    assert shep["matched_player"] is not None
    assert "shepherd" in shep["matched_player"]["official_name"].lower()

    phil = _find("GLENN PHILIPS")
    assert phil["matched_player"] is not None
    assert "phillips" in phil["matched_player"]["official_name"].lower()

    jit = _find("JITESH SHARAM")
    assert jit["matched_player"] is not None
    assert jit["matched_player"]["official_name"].lower() in ("jitesh sharma", "jm sharma")

    # Single-word abbreviated names must be flagged ambiguous (NEVER silently assigned!)
    siraj = _find("SIRAJ")
    assert siraj["resolution_status"] == "ambiguous"
    assert len(siraj["candidates"]) >= 1
    assert "siraj" in siraj["candidates"][0]["official_name"].lower()

    wash = _find("WASHIGTON")
    assert wash["resolution_status"] == "ambiguous"
    assert len(wash["candidates"]) >= 1
    assert "sundar" in wash["candidates"][0]["official_name"].lower() or "washington" in wash["candidates"][0]["official_name"].lower()

    # Batting/bowling impact role detection
    dube = _find("Shivam Dube")
    assert dube["is_impact"] is True and dube["impact_role"] == "batting"
    chahal = _find("Yuzvendra Chahal")
    assert chahal["is_impact"] is True and chahal["impact_role"] == "bowling"


def test_whatsapp_multiple_teams_single_message():
    chat = """[28/12/26, 9:00 PM] Admin: Team Alpha
1. Virat Kohli (C)
2. Rishabh Pant (WK)
3. Jasprit Bumrah
Team Beta
1. Rohit Sharma (C)
2. Sanju Samson (WK)
3. Rashid Khan"""
    r = client.post("/api/whatsapp/parse", json={"raw_chat": chat})
    assert r.status_code == 200
    assert r.json()["summary"]["teams_count"] == 2
    assert r.json()["summary"]["total_entries"] == 6


def test_whatsapp_results_and_exports_on_existing_snapshot():
    r = client.get("/api/whatsapp/results/1")
    assert r.status_code == 200
    body = r.json()
    for key in (
        "winner", "awards", "team_mvps", "top2_comparison",
        "ai_summary", "verification_report", "simulation_results",
        "pitch_rankings", "whatsapp_share_text", "sources", "teams",
    ):
        assert key in body

    xr = client.get("/api/whatsapp/results/1/export/xlsx")
    assert xr.status_code == 200
    assert len(xr.content) > 2000

    tr = client.get("/api/whatsapp/results/1/export/whatsapp-text")
    assert tr.status_code == 200
    assert "WINNER" in tr.text
