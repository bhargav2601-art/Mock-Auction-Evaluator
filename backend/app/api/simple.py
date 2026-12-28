import re
import uuid
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Player, ResearchJob
from app.services.identity_resolver import normalize_name
from app.services.whatsapp_evaluator import run_whatsapp_evaluation_job
from app.services.whatsapp_parser import (
    PlayerFuzzyIndex,
    _is_noise_line,
    _strip_role_tokens,
)

router = APIRouter(prefix="/api/simple", tags=["Simple 4-Step Squad Analyser"])


class SimpleTeamInput(BaseModel):
    team_name: str = Field(..., min_length=1, max_length=80)
    players_text: str = Field("", max_length=25000)
    impact_text: str = Field("", max_length=5000)


class SimpleParseReq(BaseModel):
    teams: list[SimpleTeamInput] = Field(..., min_length=1, max_length=16)


class CricbuzzLookupReq(BaseModel):
    url: str = Field(..., min_length=12, max_length=400)


class SimplePlayerRef(BaseModel):
    player_id: int
    batting_order: Optional[int] = None
    is_impact: bool = False
    impact_role: Optional[str] = None
    is_captain: bool = False
    is_wicketkeeper: bool = False


class SimpleTeamVerified(BaseModel):
    team_name: str
    short_code: str
    players: list[SimplePlayerRef]


class SimpleAnalyseReq(BaseModel):
    auction_name: str = Field("Squad Evaluation", min_length=2, max_length=160)
    teams: list[SimpleTeamVerified] = Field(..., min_length=1)
    iterations: int = Field(10000, ge=200, le=25000)
    evaluation_mode: str = Field("all_teams", pattern="^(all_teams|strict_ipl)$")
    methodology_version: str = Field("IPL-SI-v2.0", pattern=r"^(IPL-SI-v1\.0|IPL-SI-v2\.0)$")
    xi_mode: str = Field("optimized", pattern="^(optimized|submitted)$")


def _split_entries(text: str) -> list[str]:
    if not text or not text.strip():
        return []
    out: list[str] = []
    for raw_line in text.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        # Support comma-separated lists on one line
        if "," in line and len(line.split(",")) >= 2:
            for part in line.split(","):
                p = part.strip()
                if p and not _is_noise_line(p):
                    out.append(p)
        else:
            if not _is_noise_line(line):
                out.append(line)
    return out


def _make_short_code(name: str, used: set[str], fallback_idx: int) -> str:
    words = re.findall(r"[A-Za-z0-9]+", name)
    if len(words) >= 2:
        base = (words[0][:2] + words[1][:2]).upper()
    elif words:
        base = words[0][:4].upper()
    else:
        base = f"TM{fallback_idx}"
    code = base
    k = 2
    while code in used:
        code = f"{base[:3]}{k}"
        k += 1
    used.add(code)
    return code


@router.post("/parse")
def parse_simple_teams(req: SimpleParseReq, db: Session = Depends(get_db)):
    matcher = PlayerFuzzyIndex(db)
    used_codes: set[str] = set()
    teams_out = []
    global_counts: dict[int, list[str]] = {}
    summary = {"teams_count": len(req.teams), "total_entries": 0, "matched": 0, "auto_corrected": 0, "ambiguous": 0, "unrecognized": 0}

    for idx, t in enumerate(req.teams, start=1):
        tname = t.team_name.strip() or f"Team {idx}"
        code = _make_short_code(tname, used_codes, idx)
        players_out = []
        seen_in_team: set[int] = set()
        bat_order = 0

        combined_entries = [(raw, False) for raw in _split_entries(t.players_text)] + [
            (raw, True) for raw in _split_entries(t.impact_text)
        ]

        for raw_entry, is_impact_box in combined_entries:
            clean_name, flags = _strip_role_tokens(raw_entry)
            if not clean_name or len(clean_name) < 2:
                continue
            summary["total_entries"] += 1
            res = matcher.resolve(clean_name)
            st = res["status"]
            if st == "matched":
                summary["matched"] += 1
            elif st == "auto_corrected":
                summary["auto_corrected"] += 1
            elif st == "ambiguous":
                summary["ambiguous"] += 1
            else:
                summary["unrecognized"] += 1

            is_imp = is_impact_box or (flags["impact_role"] is not None)
            this_order = None
            if not is_imp:
                bat_order += 1
                this_order = bat_order

            mp = res.get("matched_player")
            dup = False
            if mp:
                if mp["id"] in seen_in_team:
                    dup = True
                seen_in_team.add(mp["id"])
                global_counts.setdefault(mp["id"], []).append(tname)

            players_out.append({
                "entry_id": f"{code}-{len(players_out) + 1}",
                "raw_input": raw_entry,
                "clean_input": clean_name,
                "batting_order": this_order,
                "is_impact": is_imp,
                "impact_role": flags["impact_role"] or ("general" if is_imp else None),
                "is_captain": flags["is_captain"],
                "is_wicketkeeper": flags["is_wicketkeeper"] or bool(mp and mp["is_wicketkeeper"]),
                "is_duplicate_in_team": dup,
                "resolution_status": st,
                "confidence": res["confidence"],
                "reason": res.get("reason"),
                "matched_player": mp,
                "candidates": res["candidates"],
            })

        xi_count = sum(1 for p in players_out if not p["is_impact"])
        os_count = sum(1 for p in players_out if not p["is_impact"] and p["matched_player"] and p["matched_player"]["is_overseas"])
        warnings = []
        if xi_count < 11:
            warnings.append(f"Only {xi_count} starters entered (11 expected for full XI).")
        if os_count > 4:
            warnings.append(f"{os_count} overseas starters entered (max 4 allowed in IPL XI).")
        teams_out.append({
            "team_name": tname,
            "owner_name": tname,
            "short_code": code,
            "xi_count": xi_count,
            "overseas_xi_count": os_count,
            "warnings": warnings,
            "players": players_out,
        })

    cross_dups = [
        {"player_name": matcher.by_id[pid].official_name, "teams": sorted(set(tnames))}
        for pid, tnames in global_counts.items()
        if len(set(tnames)) > 1
    ]
    return {"summary": summary, "cross_team_duplicates": cross_dups, "teams": teams_out}


@router.post("/cricbuzz-lookup")
def lookup_cricbuzz_profile(req: CricbuzzLookupReq, db: Session = Depends(get_db)):
    """
    Resolve a user-provided Cricbuzz player profile URL cleanly and lawfully.
    Respects access controls (never bypasses paywalls/CAPTCHAs/403s).
    Extracts canonical player slug/name from the URL (and public title metadata if reachable),
    matches or inserts a verified-URL Player record preserving NULL stats rather than fabricating data.
    """
    raw_url = req.url.strip()
    parsed = urlparse(raw_url)
    if parsed.scheme not in ("http", "https") or "cricbuzz.com" not in (parsed.netloc or "").lower():
        raise HTTPException(status_code=400, detail="Please enter a valid Cricbuzz player profile URL (e.g. https://www.cricbuzz.com/profiles/1413/virat-kohli).")

    m = re.search(r"/profiles/(\d+)(?:/([a-z0-9\-]+))?", parsed.path, re.IGNORECASE)
    if not m:
        raise HTTPException(status_code=400, detail="URL does not match Cricbuzz profile format (/profiles/<id>/<player-name>).")

    cb_id = m.group(1)
    slug = (m.group(2) or "").replace("-", " ").strip()
    display_name = slug.title() if slug else f"Player {cb_id}"
    fetch_status = "url_slug_only"

    # Attempt a single polite public metadata fetch (strictly respects blocks/timeouts)
    try:
        with httpx.Client(timeout=4.0, follow_redirects=True, headers={"User-Agent": "IPL-Squad-Intelligence/1.0"}) as client:
            resp = client.get(raw_url)
            if resp.status_code == 200:
                tm = re.search(r"<title[^>]*>(.*?)</title>", resp.text, re.IGNORECASE | re.DOTALL)
                if tm:
                    title_clean = re.sub(r"\s*[-|–].*$", "", tm.group(1)).strip()
                    title_clean = re.sub(r"\b(?:Profile|Stats|Career|Info|Biography)\b.*$", "", title_clean, flags=re.IGNORECASE).strip()
                    if 2 <= len(title_clean) <= 80:
                        display_name = title_clean
                        fetch_status = "public_metadata_fetched"
            else:
                fetch_status = f"remote_status_{resp.status_code}_fallback_slug"
    except Exception:
        fetch_status = "network_unavailable_fallback_slug"

    # Check if this player already exists in our verified DB
    matcher = PlayerFuzzyIndex(db)
    match_res = matcher.resolve(display_name)
    if match_res.get("matched_player"):
        mp = match_res["matched_player"]
        # Attach Cricbuzz profile reference to existing verified player if missing
        p = db.get(Player, mp["id"])
        if p:
            refs = list(p.source_references or [])
            cb_ref = f"cricbuzz:{cb_id}"
            if cb_ref not in refs:
                refs.append(cb_ref)
                p.source_references = refs
                db.commit()
        return {
            "status": "linked_existing",
            "fetch_status": fetch_status,
            "cricbuzz_url": raw_url,
            "player": mp,
            "note": f"Linked Cricbuzz profile to existing verified player '{mp['official_name']}'.",
        }

    # Create a new Player record marked strictly with insufficient data (ZERO fabricated stats!)
    uniq = f"{display_name} (CB-{cb_id})"
    existing_cb = db.query(Player).filter(Player.unique_name == uniq).first()
    if existing_cb:
        p = existing_cb
    else:
        p = Player(
            cricsheet_id=None,
            espn_id=None,
            official_name=display_name,
            unique_name=uniq,
            nationality=None,
            is_indian=False,
            is_overseas=False,
            is_capped=None,
            primary_role="Unknown",
            is_wicketkeeper=False,
            is_active_recent=False,
            overall_rating=None,
            data_confidence=0.0,
            total_t20_matches=0,
            total_ipl_matches=0,
            total_t20i_matches=0,
            missing_fields=["t20_ball_by_ball_stats", "nationality", "date_of_birth", "batting_hand", "bowling_style"],
            source_references=[f"cricbuzz:{cb_id}", raw_url],
        )
        db.add(p)
        db.commit()
        db.refresh(p)

    return {
        "status": "added_insufficient_data",
        "fetch_status": fetch_status,
        "cricbuzz_url": raw_url,
        "player": {
            "id": p.id,
            "official_name": p.official_name,
            "unique_name": p.unique_name,
            "primary_role": p.primary_role,
            "nationality": p.nationality,
            "is_overseas": p.is_overseas,
            "is_wicketkeeper": p.is_wicketkeeper,
            "total_t20_matches": 0,
            "total_ipl_matches": 0,
            "overall_rating": None,
            "data_confidence": 0.0,
            "match_score": 100.0,
        },
        "note": (
            f"Added '{p.official_name}' from Cricbuzz profile reference. Because full ball-by-ball statistics "
            "are not available via open APIs, stats remain NULL (insufficient data) rather than fabricated."
        ),
    }


@router.post("/analyse")
def analyse_simple_teams(req: SimpleAnalyseReq, bg: BackgroundTasks, db: Session = Depends(get_db)):
    job_id = f"si-{uuid.uuid4().hex[:10]}"
    job = ResearchJob(
        id=job_id,
        job_type="simple_evaluate",
        status="queued",
        progress=0.0,
        message="Verifying player identities…",
        result_summary={"processed_players": 0, "total_unique_players": 0, "completed_source_checks": 0, "stage": "Verifying player identities"},
    )
    db.add(job)
    db.commit()

    payload = [
        {
            "owner_name": t.team_name,
            "team_name": t.team_name,
            "short_code": t.short_code,
            "players": [p.model_dump() for p in t.players],
        }
        for t in req.teams
    ]
    bg.add_task(
        run_whatsapp_evaluation_job,
        job_id,
        req.auction_name,
        payload,
        None,
        req.iterations,
        req.evaluation_mode,
        req.methodology_version,
        req.xi_mode,
    )
    return {"job_id": job_id, "status": "queued"}
