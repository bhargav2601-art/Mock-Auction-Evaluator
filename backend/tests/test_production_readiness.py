import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.config import Settings
from app.main import app

client = TestClient(app)


def test_health_endpoints_report_db_and_data_readiness():
    for path in ("/api/health", "/health"):
        r = client.get(path)
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["db_ok"] is True
        assert body["data_ready"] is True
        assert body["players_count"] >= 19000
        assert body["matches_count"] >= 5000
        assert body["cors_origin_regex_enabled"] is True


def test_cors_preflight_allows_vercel_prod_and_preview_origins():
    for origin in (
        "https://mock-auction-evaluator.vercel.app",
        "https://mock-auction-evaluator-git-main-bhargav.vercel.app",
        "https://mock-auction-evaluator.pages.dev",
        "https://mock-auction-evaluator.bhargav.workers.dev",
        "http://localhost:3000",
    ):
        r = client.options(
            "/api/simple/parse",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert r.status_code == 200, f"CORS preflight failed for {origin}"
        assert r.headers.get("access-control-allow-origin") == origin


def test_cors_rejects_untrusted_origin():
    r = client.options(
        "/api/simple/parse",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert r.headers.get("access-control-allow-origin") is None


def test_settings_normalizes_trailing_slashes_and_postgres_urls():
    s = Settings(
        cors_origins="https://my-app.vercel.app/, http://localhost:3000/ ",
        database_url="postgres://user:pw@host:5432/db",
    )
    assert s.cors_origin_list == ["https://my-app.vercel.app", "http://localhost:3000"]
    assert s.normalized_database_url == "postgresql+psycopg://user:pw@host:5432/db"

    s2 = Settings(database_url="postgresql://user:pw@host:5432/db")
    assert s2.normalized_database_url == "postgresql+psycopg://user:pw@host:5432/db"
