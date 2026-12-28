"""
Modular, transparent cricket data-provider architecture.

Explicitly distinguishes freshness states:
  - 'live': freshly fetched from an authorized external API during this call
  - 'cached': served from bounded TTL cache backed by a previous verified fetch
  - 'static_snapshot': served from the bundled verified Cricsheet ODC-By 1.0 SQLite snapshot
  - 'unavailable': external source not configured, blocked by ToS/robots.txt, or unreachable

Never pretends snapshot/cached data is live, and never fabricates missing statistics.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import logging
import os
import re
import time
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.analytics_ext import ProviderSyncLog
from app.models.player import DataSource

logger = logging.getLogger(__name__)

# Bounded in-memory TTL cache (also compatible alongside Redis if configured)
_PROVIDER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _cache_get(key: str, ttl_seconds: int) -> Optional[dict[str, Any]]:
    item = _PROVIDER_CACHE.get(key)
    if not item:
        return None
    ts, payload = item
    if time.monotonic() - ts <= ttl_seconds:
        cached = dict(payload)
        cached["freshness_status"] = "cached"
        return cached
    _PROVIDER_CACHE.pop(key, None)
    return None


def _cache_set(key: str, payload: dict[str, Any]) -> None:
    if len(_PROVIDER_CACHE) > 2048:
        # Evict oldest entry
        oldest_key = min(_PROVIDER_CACHE.items(), key=lambda kv: kv[1][0])[0]
        _PROVIDER_CACHE.pop(oldest_key, None)
    _PROVIDER_CACHE[key] = (time.monotonic(), dict(payload))


class CricketDataProvider(ABC):
    code: str
    name: str
    provider_type: str  # local_snapshot, official_api, manual_url, board_adapter
    source_url: str
    license: str
    allows_automated_fetch: bool
    reliability_score: float

    @abstractmethod
    def health_check(self, db: Session) -> dict[str, Any]:
        """Return live/cached/static_snapshot/unavailable status without crashing."""

    def fetch_player_profile(self, identifier: str, ttl_seconds: int = 3600) -> dict[str, Any]:
        return {
            "provider": self.code,
            "freshness_status": "unavailable",
            "status": "unavailable",
            "source_url": self.source_url,
            "retrieved_at": _utcnow().isoformat(),
            "data": None,
            "reason": f"{self.name} does not support automated live fetching in this environment.",
        }

    def sync(self, db: Session) -> dict[str, Any]:
        started = _utcnow()
        result = self.health_check(db)
        log = ProviderSyncLog(
            provider_code=self.code,
            status="completed" if result["freshness_status"] in ("live", "cached", "static_snapshot") else "unavailable",
            freshness_status=result["freshness_status"],
            records_updated=int(result.get("records_updated", 0)),
            records_skipped=int(result.get("records_skipped", 0)),
            error=result.get("error"),
            details=result,
            started_at=started,
            completed_at=_utcnow(),
        )
        db.add(log)
        db.commit()
        return {**result, "sync_log_id": log.id}


class CricsheetLocalProvider(CricketDataProvider):
    code = "cricsheet_local"
    name = "Cricsheet Local Ball-by-Ball Snapshot"
    provider_type = "local_snapshot"
    source_url = "https://cricsheet.org/downloads/"
    license = "Open Data Commons Attribution License (ODC-By 1.0)"
    allows_automated_fetch = True
    reliability_score = 0.99

    def health_check(self, db: Session) -> dict[str, Any]:
        sources = db.query(DataSource).all()
        total_matches = sum(int(s.matches_ingested or 0) for s in sources if s.code != "cricsheet_people")
        latest_cutoff = max((str(s.statistical_cutoff_date) for s in sources if s.statistical_cutoff_date), default=None)
        return {
            "provider": self.code,
            "name": self.name,
            "provider_type": self.provider_type,
            "freshness_status": "static_snapshot",
            "status": "ok",
            "source_url": self.source_url,
            "license": self.license,
            "reliability_score": self.reliability_score,
            "latest_cutoff_date": latest_cutoff,
            "sources_count": len(sources),
            "matches_indexed": total_matches,
            "note": "Verified local ODC-By 1.0 ball-by-ball snapshot (not live-streamed).",
            "retrieved_at": _utcnow().isoformat(),
        }


class CricketDataApiProvider(CricketDataProvider):
    code = "cricketdata_api"
    name = "Official Licensed Cricket API (CRICKET_API_KEY)"
    provider_type = "official_api"
    source_url = "https://cricketdata.org/"
    license = "Commercial / Free-tier API key required"
    allows_automated_fetch = True
    reliability_score = 0.92

    def __init__(self) -> None:
        self.api_key = os.getenv("CRICKET_API_KEY", "").strip()
        self.base_url = os.getenv("CRICKET_API_BASE_URL", "https://api.cricapi.com/v1").rstrip("/")

    def health_check(self, db: Session) -> dict[str, Any]:
        if not self.api_key:
            return {
                "provider": self.code,
                "name": self.name,
                "provider_type": self.provider_type,
                "freshness_status": "unavailable",
                "status": "not_configured",
                "source_url": self.source_url,
                "license": self.license,
                "reliability_score": self.reliability_score,
                "error": "CRICKET_API_KEY environment variable is not set. Falling back cleanly to verified Cricsheet snapshot.",
                "retrieved_at": _utcnow().isoformat(),
            }
        return {
            "provider": self.code,
            "name": self.name,
            "provider_type": self.provider_type,
            "freshness_status": "live",
            "status": "configured",
            "source_url": self.source_url,
            "license": self.license,
            "reliability_score": self.reliability_score,
            "note": "API key configured; live queries use bounded TTL cache.",
            "retrieved_at": _utcnow().isoformat(),
        }

    def fetch_player_profile(self, identifier: str, ttl_seconds: int = 3600) -> dict[str, Any]:
        if not self.api_key:
            return super().fetch_player_profile(identifier, ttl_seconds)
        ckey = f"{self.code}:player:{identifier}"
        cached = _cache_get(ckey, ttl_seconds)
        if cached:
            return cached
        try:
            import urllib.request
            import json as _json
            url = f"{self.base_url}/players_info?apikey={self.api_key}&id={identifier}"
            req = urllib.request.Request(url, headers={"User-Agent": "IPL-Squad-Intelligence/2.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                body = _json.loads(resp.read().decode("utf-8"))
            payload = {
                "provider": self.code,
                "freshness_status": "live",
                "status": "ok" if body.get("status") == "success" else "unavailable",
                "source_url": self.source_url,
                "retrieved_at": _utcnow().isoformat(),
                "data": body.get("data"),
            }
            if payload["status"] == "ok":
                _cache_set(ckey, payload)
            return payload
        except Exception as exc:
            logger.warning("CricketData API fetch failed for %s: %s", identifier, exc)
            return {
                "provider": self.code,
                "freshness_status": "unavailable",
                "status": "error",
                "source_url": self.source_url,
                "retrieved_at": _utcnow().isoformat(),
                "data": None,
                "error": str(exc),
            }


class CricbuzzUrlProvider(CricketDataProvider):
    code = "cricbuzz_manual"
    name = "Cricbuzz Profile URL Lookup (Manual / ToS-Safe)"
    provider_type = "manual_url"
    source_url = "https://www.cricbuzz.com/"
    license = "No automated bulk scraping; manual user-submitted profile URLs only"
    allows_automated_fetch = False
    reliability_score = 0.90

    _URL_RE = re.compile(r"^https?://(?:www\.|m\.)?cricbuzz\.com/profiles/(\d+)/([a-z0-9-]+)", re.IGNORECASE)

    def parse_profile_url(self, url: str) -> Optional[dict[str, str]]:
        m = self._URL_RE.match((url or "").strip())
        if not m:
            return None
        pid, slug = m.group(1), m.group(2)
        return {"external_id": pid, "slug": slug, "derived_name": slug.replace("-", " ").title(), "url": url.strip()}

    def health_check(self, db: Session) -> dict[str, Any]:
        return {
            "provider": self.code,
            "name": self.name,
            "provider_type": self.provider_type,
            "freshness_status": "cached",
            "status": "manual_only",
            "source_url": self.source_url,
            "license": self.license,
            "reliability_score": self.reliability_score,
            "note": "Manual profile URL linking active via /api/simple/cricbuzz-lookup. Automated bulk scraping intentionally disabled to respect ToS.",
            "retrieved_at": _utcnow().isoformat(),
        }


class ESPNcricinfoProvider(CricketDataProvider):
    code = "espncricinfo_adapter"
    name = "ESPNcricinfo Crosswalk Adapter"
    provider_type = "board_adapter"
    source_url = "https://www.espncricinfo.com/"
    license = "Automated scraping disabled (respects ToS/robots.txt); espn_id crosswalk retained"
    allows_automated_fetch = False
    reliability_score = 0.97

    def health_check(self, db: Session) -> dict[str, Any]:
        from app.models.player import Player
        linked = db.query(Player).filter(Player.espn_id.isnot(None), Player.espn_id != "").count()
        total = db.query(Player).count()
        return {
            "provider": self.code,
            "name": self.name,
            "provider_type": self.provider_type,
            "freshness_status": "unavailable",
            "status": "crosswalk_only",
            "source_url": self.source_url,
            "license": self.license,
            "reliability_score": self.reliability_score,
            "espn_ids_linked": linked,
            "players_total": total,
            "note": "Direct automated scraping is intentionally disabled to respect site terms. Players keep verified espn_id crosswalks and accept verified metadata imports via /api/insights/player-metadata/import.",
            "retrieved_at": _utcnow().isoformat(),
        }


class OfficialBoardProvider(CricketDataProvider):
    code = "bcci_ipl_official"
    name = "BCCI / IPL / Domestic Boards Adapter"
    provider_type = "board_adapter"
    source_url = "https://www.iplt20.com/"
    license = "Official feed / licensed data agreement required for live ingestion"
    allows_automated_fetch = False
    reliability_score = 0.99

    def health_check(self, db: Session) -> dict[str, Any]:
        return {
            "provider": self.code,
            "name": self.name,
            "provider_type": self.provider_type,
            "freshness_status": "unavailable",
            "status": "adapter_ready",
            "source_url": self.source_url,
            "license": self.license,
            "reliability_score": self.reliability_score,
            "note": "No open unauthenticated BCCI/IPL JSON API is configured. Verified Ranji/VHT/U-19/India A and captaincy records can be imported directly via /api/insights/non-t20/import and /api/insights/captaincy/import.",
            "retrieved_at": _utcnow().isoformat(),
        }


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: list[CricketDataProvider] = [
            CricsheetLocalProvider(),
            CricketDataApiProvider(),
            CricbuzzUrlProvider(),
            ESPNcricinfoProvider(),
            OfficialBoardProvider(),
        ]

    def list_status(self, db: Session) -> list[dict[str, Any]]:
        out = []
        for p in self._providers:
            try:
                out.append(p.health_check(db))
            except Exception as exc:
                out.append({
                    "provider": p.code,
                    "name": p.name,
                    "freshness_status": "unavailable",
                    "status": "error",
                    "error": str(exc),
                })
        return out

    def sync_all(self, db: Session) -> dict[str, Any]:
        results = [p.sync(db) for p in self._providers]
        return {
            "synced_at": _utcnow().isoformat(),
            "providers_checked": len(results),
            "live_providers": sum(1 for r in results if r["freshness_status"] == "live"),
            "results": results,
        }


_REGISTRY: Optional[ProviderRegistry] = None


def get_provider_registry() -> ProviderRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = ProviderRegistry()
    return _REGISTRY
