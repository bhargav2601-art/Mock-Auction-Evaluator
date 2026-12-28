import hashlib
import json
import logging
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from app.config import RAW_DATA_DIR
from app.models import (
    Competition,
    DataConflict,
    DataSource,
    Match,
    Player,
    PlayerAlias,
    PlayerCompetitionStat,
    PlayerMatchPerformance,
    PlayerMatchup,
    PlayerSeasonStat,
    Venue,
)
from app.services.identity_resolver import (
    IdentityRegistry,
    detect_similar_player_clusters,
    infer_indian_status,
    normalize_name,
)

logger = logging.getLogger(__name__)

# Real verified Cricsheet ODC-By competition catalog
COMPETITION_CATALOG: list[dict[str, Any]] = [
    {
        "code": "IPL",
        "zip_name": "ipl_json.zip",
        "name": "Indian Premier League",
        "format_type": "T20",
        "region": "India",
        "strength_multiplier": 1.00,
        "is_domestic_india": True,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/ipl_json.zip",
    },
    {
        "code": "T20I",
        "zip_name": "t20s_male_json.zip",
        "name": "Men's T20 Internationals",
        "format_type": "T20",
        "region": "Global",
        "strength_multiplier": 0.96,
        "is_domestic_india": False,
        "is_international": True,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/t20s_male_json.zip",
    },
    {
        "code": "SA20",
        "zip_name": "sat_male_json.zip",
        "name": "SA20",
        "format_type": "T20",
        "region": "South Africa",
        "strength_multiplier": 0.91,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/sat_male_json.zip",
    },
    {
        "code": "BBL",
        "zip_name": "bbl_male_json.zip",
        "name": "Big Bash League",
        "format_type": "T20",
        "region": "Australia",
        "strength_multiplier": 0.89,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/bbl_male_json.zip",
    },
    {
        "code": "ILT20",
        "zip_name": "ilt_male_json.zip",
        "name": "International League T20",
        "format_type": "T20",
        "region": "UAE",
        "strength_multiplier": 0.88,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/ilt_male_json.zip",
    },
    {
        "code": "PSL",
        "zip_name": "psl_male_json.zip",
        "name": "Pakistan Super League",
        "format_type": "T20",
        "region": "Pakistan",
        "strength_multiplier": 0.88,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/psl_male_json.zip",
    },
    {
        "code": "CPL",
        "zip_name": "cpl_male_json.zip",
        "name": "Caribbean Premier League",
        "format_type": "T20",
        "region": "West Indies",
        "strength_multiplier": 0.87,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/cpl_male_json.zip",
    },
    {
        "code": "MLC",
        "zip_name": "mlc_male_json.zip",
        "name": "Major League Cricket",
        "format_type": "T20",
        "region": "USA",
        "strength_multiplier": 0.87,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/mlc_male_json.zip",
    },
    {
        "code": "BLAST",
        "zip_name": "ntb_male_json.zip",
        "name": "Vitality T20 Blast",
        "format_type": "T20",
        "region": "England",
        "strength_multiplier": 0.84,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/ntb_male_json.zip",
    },
    {
        "code": "BPL",
        "zip_name": "bpl_male_json.zip",
        "name": "Bangladesh Premier League",
        "format_type": "T20",
        "region": "Bangladesh",
        "strength_multiplier": 0.83,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/bpl_male_json.zip",
    },
    {
        "code": "LPL",
        "zip_name": "lpl_male_json.zip",
        "name": "Lanka Premier League",
        "format_type": "T20",
        "region": "Sri Lanka",
        "strength_multiplier": 0.83,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/lpl_male_json.zip",
    },
    {
        "code": "SMAT",
        "zip_name": "sma_json.zip",
        "name": "Syed Mushtaq Ali Trophy",
        "format_type": "T20",
        "region": "India",
        "strength_multiplier": 0.78,
        "is_domestic_india": True,
        "is_international": False,
        "is_non_standard_format": False,
        "source_url": "https://cricsheet.org/downloads/sma_json.zip",
    },
    {
        "code": "HUNDRED",
        "zip_name": "hnd_male_json.zip",
        "name": "The Hundred (Men's 100-ball)",
        "format_type": "100-ball",
        "region": "England",
        "strength_multiplier": 0.86,
        "is_domestic_india": False,
        "is_international": False,
        "is_non_standard_format": True,
        "source_url": "https://cricsheet.org/downloads/hnd_male_json.zip",
    },
]

COMP_BY_CODE = {c["code"]: c for c in COMPETITION_CATALOG}

INDIA_CITIES_AND_HINTS = {
    "mumbai", "delhi", "new delhi", "chennai", "bengaluru", "bangalore", "kolkata",
    "hyderabad", "jaipur", "mohali", "chandigarh", "ahmedabad", "pune", "lucknow",
    "dharamsala", "guwahati", "visakhapatnam", "indore", "nagpur", "rajkot", "ranchi",
    "cuttack", "kanpur", "thiruvananthapuram", "kochi", "cuddalore", "vadodara",
    "surat", "raipur", "dehradun", "mullanpur", "navi mumbai", "wankhede", "chinnaswamy",
    "eden gardens", "chepauk", "arun jaitley", "feroz shah kotla", "narendra modi",
    "ekana", "sawai mansingh", "brabourne", "dy patil", "rajiv gandhi",
}

KNOCKOUT_STAGES = ("final", "qualifier", "eliminator", "semi final", "semifinal", "playoff")
BOWLER_WICKET_KINDS = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
NON_BATTER_DISMISSALS = {"retired hurt", "retired out"}

TOP_T20I_TEAMS = {
    "india", "australia", "england", "south africa", "new zealand",
    "pakistan", "west indies", "sri lanka", "bangladesh", "afghanistan",
    "ireland", "zimbabwe", "netherlands", "scotland", "namibia", "nepal", "usa", "united states of america",
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _parse_date(date_str: Optional[str]) -> Optional[date]:
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _is_india_venue(venue: str, city: Optional[str], comp_code: str) -> bool:
    if comp_code in ("IPL", "SMAT"):
        # Exclude rare overseas IPL legs (2009 South Africa, 2014/2020/2021 UAE)
        vlow = f"{venue or ''} {city or ''}".lower()
        overseas_ipl = ("dubai", "abu dhabi", "sharjah", "cape town", "johannesburg",
                        "durban", "centurion", "port elizabeth", "bloemfontein", "kimberley", "east london")
        if any(x in vlow for x in overseas_ipl):
            return False
        return True
    vlow = f"{venue or ''} {city or ''}".lower()
    return any(h in vlow for h in INDIA_CITIES_AND_HINTS)


def _new_stat_bucket() -> dict[str, Any]:
    return {
        "matches": 0,
        "bat_innings": 0,
        "runs": 0,
        "balls_faced": 0,
        "dismissals": 0,
        "not_outs": 0,
        "highest_score": 0,
        "fifties": 0,
        "hundreds": 0,
        "fours": 0,
        "sixes": 0,
        "bat_dots": 0,
        "pos_sum": 0.0,
        "pos_count": 0,
        "innings_runs": [],
        "pp_runs": 0, "pp_balls": 0, "pp_outs": 0,
        "mid_runs": 0, "mid_balls": 0, "mid_outs": 0,
        "death_runs": 0, "death_balls": 0, "death_outs": 0,
        "chase_runs": 0, "chase_balls": 0, "chase_outs": 0,
        "india_bat_runs": 0, "india_bat_balls": 0,
        "pressure_bat_runs": 0, "pressure_bat_balls": 0,
        "bowl_innings": 0,
        "balls_bowled": 0,
        "runs_conceded": 0,
        "wickets": 0,
        "bowl_dots": 0,
        "bowl_fours": 0,
        "bowl_sixes": 0,
        "wides": 0,
        "noballs": 0,
        "match_wkts": [],
        "pp_bowl_balls": 0, "pp_bowl_runs": 0, "pp_bowl_wkts": 0, "pp_bowl_dots": 0,
        "mid_bowl_balls": 0, "mid_bowl_runs": 0, "mid_bowl_wkts": 0, "mid_bowl_dots": 0,
        "death_bowl_balls": 0, "death_bowl_runs": 0, "death_bowl_wkts": 0, "death_bowl_dots": 0,
        "india_bowl_balls": 0, "india_bowl_runs": 0, "india_bowl_wkts": 0,
        "pressure_bowl_balls": 0, "pressure_bowl_runs": 0, "pressure_bowl_wkts": 0,
    }


def _merge_match_into_bucket(b: dict[str, Any], m: dict[str, Any]) -> None:
    b["matches"] += 1
    if m["balls_faced"] > 0 or m["dismissed"]:
        b["bat_innings"] += 1
        r = m["runs"]
        b["runs"] += r
        b["balls_faced"] += m["balls_faced"]
        b["fours"] += m["fours"]
        b["sixes"] += m["sixes"]
        b["bat_dots"] += m["bat_dots"]
        b["innings_runs"].append(r)
        if r > b["highest_score"]:
            b["highest_score"] = r
        if 50 <= r < 100:
            b["fifties"] += 1
        elif r >= 100:
            b["hundreds"] += 1
        if m["dismissed"]:
            b["dismissals"] += 1
        else:
            b["not_outs"] += 1
        if m["bat_position"] is not None:
            b["pos_sum"] += m["bat_position"]
            b["pos_count"] += 1

    for k in (
        "pp_runs", "pp_balls", "pp_outs", "mid_runs", "mid_balls", "mid_outs",
        "death_runs", "death_balls", "death_outs", "chase_runs", "chase_balls", "chase_outs",
        "india_bat_runs", "india_bat_balls", "pressure_bat_runs", "pressure_bat_balls",
    ):
        b[k] += m[k]

    if m["balls_bowled"] > 0 or m["wides"] > 0 or m["noballs"] > 0:
        b["bowl_innings"] += 1
        b["match_wkts"].append(m["wickets"])
    for k in (
        "balls_bowled", "runs_conceded", "wickets", "bowl_dots", "bowl_fours", "bowl_sixes",
        "wides", "noballs",
        "pp_bowl_balls", "pp_bowl_runs", "pp_bowl_wkts", "pp_bowl_dots",
        "mid_bowl_balls", "mid_bowl_runs", "mid_bowl_wkts", "mid_bowl_dots",
        "death_bowl_balls", "death_bowl_runs", "death_bowl_wkts", "death_bowl_dots",
        "india_bowl_balls", "india_bowl_runs", "india_bowl_wkts",
        "pressure_bowl_balls", "pressure_bowl_runs", "pressure_bowl_wkts",
    ):
        b[k] += m[k]


def _finalize_bucket_metrics(b: dict[str, Any]) -> dict[str, Any]:
    import numpy as np

    runs = b["runs"]
    balls_f = b["balls_faced"]
    outs = b["dismissals"]
    bat_avg = round(runs / outs, 4) if outs > 0 else (float(runs) if b["bat_innings"] > 0 else None)
    bat_sr = round((runs * 100.0) / balls_f, 4) if balls_f > 0 else None
    boundary_pct = round(((b["fours"] + b["sixes"]) * 100.0) / balls_f, 4) if balls_f > 0 else None
    six_pct = round((b["sixes"] * 100.0) / balls_f, 4) if balls_f > 0 else None
    bat_dot_pct = round((b["bat_dots"] * 100.0) / balls_f, 4) if balls_f > 0 else None
    avg_pos = round(b["pos_sum"] / b["pos_count"], 2) if b["pos_count"] > 0 else None

    consistency = None
    if len(b["innings_runs"]) >= 5:
        arr = np.array(b["innings_runs"], dtype=float)
        mean_r = float(np.mean(arr))
        if mean_r > 0:
            # Score where lower volatility & >=20 runs rate lift consistency (0..100)
            twenty_plus = float(np.mean(arr >= 20))
            consistency = round(min(100.0, max(0.0, 50.0 * twenty_plus + 50.0 * (1.0 / (1.0 + float(np.std(arr)) / (mean_r + 10.0))))), 2)

    bb = b["balls_bowled"]
    rc = b["runs_conceded"]
    wk = b["wickets"]
    bowl_avg = round(rc / wk, 4) if wk > 0 else None
    bowl_econ = round((rc * 6.0) / bb, 4) if bb > 0 else None
    bowl_sr = round(bb / wk, 4) if wk > 0 else None
    bowl_dot_pct = round((b["bowl_dots"] * 100.0) / bb, 4) if bb > 0 else None
    bowl_boundary_pct = round(((b["bowl_fours"] + b["bowl_sixes"]) * 100.0) / bb, 4) if bb > 0 else None

    wkt_consistency = None
    if len(b["match_wkts"]) >= 5:
        warr = np.array(b["match_wkts"], dtype=float)
        wkt_consistency = round(min(100.0, float(np.mean(warr >= 1)) * 100.0), 2)

    return {
        "matches": b["matches"],
        "bat_innings": b["bat_innings"],
        "runs": runs,
        "balls_faced": balls_f,
        "dismissals": outs,
        "not_outs": b["not_outs"],
        "highest_score": b["highest_score"] if b["bat_innings"] > 0 else None,
        "fifties": b["fifties"],
        "hundreds": b["hundreds"],
        "fours": b["fours"],
        "sixes": b["sixes"],
        "bat_dots": b["bat_dots"],
        "bat_avg": bat_avg,
        "bat_sr": bat_sr,
        "boundary_pct": boundary_pct,
        "six_pct": six_pct,
        "bat_dot_pct": bat_dot_pct,
        "batting_consistency": consistency,
        "avg_bat_position": avg_pos,
        "pp_runs": b["pp_runs"], "pp_balls": b["pp_balls"], "pp_outs": b["pp_outs"],
        "mid_runs": b["mid_runs"], "mid_balls": b["mid_balls"], "mid_outs": b["mid_outs"],
        "death_runs": b["death_runs"], "death_balls": b["death_balls"], "death_outs": b["death_outs"],
        "chase_runs": b["chase_runs"], "chase_balls": b["chase_balls"], "chase_outs": b["chase_outs"],
        "india_bat_runs": b["india_bat_runs"], "india_bat_balls": b["india_bat_balls"],
        "pressure_bat_runs": b["pressure_bat_runs"], "pressure_bat_balls": b["pressure_bat_balls"],
        "bowl_innings": b["bowl_innings"],
        "balls_bowled": bb,
        "runs_conceded": rc,
        "wickets": wk,
        "bowl_dots": b["bowl_dots"],
        "bowl_fours": b["bowl_fours"],
        "bowl_sixes": b["bowl_sixes"],
        "wides": b["wides"],
        "noballs": b["noballs"],
        "bowl_avg": bowl_avg,
        "bowl_econ": bowl_econ,
        "bowl_sr": bowl_sr,
        "bowl_dot_pct": bowl_dot_pct,
        "bowl_boundary_pct": bowl_boundary_pct,
        "wicket_consistency": wkt_consistency,
        "pp_bowl_balls": b["pp_bowl_balls"], "pp_bowl_runs": b["pp_bowl_runs"], "pp_bowl_wkts": b["pp_bowl_wkts"], "pp_bowl_dots": b["pp_bowl_dots"],
        "mid_bowl_balls": b["mid_bowl_balls"], "mid_bowl_runs": b["mid_bowl_runs"], "mid_bowl_wkts": b["mid_bowl_wkts"], "mid_bowl_dots": b["mid_bowl_dots"],
        "death_bowl_balls": b["death_bowl_balls"], "death_bowl_runs": b["death_bowl_runs"], "death_bowl_wkts": b["death_bowl_wkts"], "death_bowl_dots": b["death_bowl_dots"],
        "india_bowl_balls": b["india_bowl_balls"], "india_bowl_runs": b["india_bowl_runs"], "india_bowl_wkts": b["india_bowl_wkts"],
        "pressure_bowl_balls": b["pressure_bowl_balls"], "pressure_bowl_runs": b["pressure_bowl_runs"], "pressure_bowl_wkts": b["pressure_bowl_wkts"],
    }


def ingest_cricsheet_corpus(
    db: Session,
    cricsheet_dir: Optional[Path] = None,
    min_year: int = 2018,
    ipl_min_year: int = 2008,
    progress_cb: Optional[Callable[[float, str], None]] = None,
) -> dict[str, Any]:
    """
    Ingest verified Cricsheet ball-by-ball JSON archives directly into PostgreSQL/SQLite.
    - Respects ODC-By attribution and records SHA-256 checksums + statistical cutoff dates.
    - Never fabricates missing statistics (pace/spin type & DOB remain NULL unless sourced).
    - Separates The Hundred (100-ball format) into its own non-standard format window.
    """
    base_dir = cricsheet_dir or (RAW_DATA_DIR / "cricsheet")
    people_csv = base_dir / "people.csv"
    registry = IdentityRegistry(people_csv if people_csv.exists() else None)
    logger.info("Loaded %d identities from Cricsheet people.csv", len(registry.by_id))

    if progress_cb:
        progress_cb(5.0, "Initializing competition catalog and data sources")

    # Reset derived stats/matches cleanly so repeated ingestion is idempotent & deterministic
    # (Preserves AuctionSessions unless explicitly requested, wait: matches/players use FK from SquadMember!)
    for c in COMPETITION_CATALOG:
        existing = db.get(Competition, c["code"])
        if existing is None:
            db.add(Competition(
                code=c["code"],
                name=c["name"],
                format_type=c["format_type"],
                region=c["region"],
                strength_multiplier=c["strength_multiplier"],
                is_domestic_india=c["is_domestic_india"],
                is_international=c["is_international"],
                is_non_standard_format=c["is_non_standard_format"],
                source_url=c["source_url"],
            ))
    db.commit()

    # In-memory accumulators keyed by cricsheet player id
    player_meta: dict[str, dict[str, Any]] = {}
    player_teams: dict[str, set[str]] = defaultdict(set)
    player_comps: dict[str, set[str]] = defaultdict(set)
    player_last_date: dict[str, date] = {}
    player_wk_signals: dict[str, int] = defaultdict(int)  # stumpings + catches with WK hint
    player_stumpings: dict[str, int] = defaultdict(int)
    player_catches: dict[str, int] = defaultdict(int)
    player_match_records: list[dict[str, Any]] = []
    # Aggregate buckets: (cid, comp_code, season) -> stats
    comp_season_buckets: dict[tuple[str, str, str], dict[str, Any]] = defaultdict(_new_stat_bucket)
    # Matchups (recent IPL/T20I/major leagues to keep DB nimble and fast)
    matchups: dict[tuple[str, str], list[int]] = {}  # (bat_cid, bowl_cid) -> [balls, runs, wkts, dots, 4s, 6s]

    # Venue aggregates
    venue_agg: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "city": None, "is_india": False, "matches": 0, "inn1": [], "inn2": [],
        "chase_wins": 0, "chase_total": 0,
        "pp_r": 0, "pp_b": 0, "mid_r": 0, "mid_b": 0, "d_r": 0, "d_b": 0,
        "bnd": 0, "tot_b": 0, "tot_r": 0,
    })

    all_matches_to_store: list[dict[str, Any]] = []
    source_summaries: list[dict[str, Any]] = []
    seen_match_ids: set[str] = set()
    global_max_date: Optional[date] = None

    total_comps = len(COMPETITION_CATALOG)
    for idx, comp in enumerate(COMPETITION_CATALOG):
        code = comp["code"]
        zip_path = base_dir / comp["zip_name"]
        if not zip_path.exists():
            logger.warning("Missing archive %s — skipping", zip_path)
            continue

        sha = _sha256_file(zip_path)
        comp_matches = 0
        comp_min_date: Optional[date] = None
        comp_max_date: Optional[date] = None
        seasons_seen: set[str] = set()

        cutoff_year = ipl_min_year if code == "IPL" else min_year
        if progress_cb:
            progress_cb(10.0 + (idx / total_comps) * 55.0, f"Parsing {comp['name']} ({comp['zip_name']})")

        with zipfile.ZipFile(zip_path, "r") as zf:
            names = [n for n in zf.namelist() if n.endswith(".json")]
            for fname in names:
                mid = Path(fname).stem
                if mid in seen_match_ids:
                    continue
                try:
                    raw = zf.read(fname)
                    data = json.loads(raw)
                except Exception:
                    continue

                info = data.get("info", {})
                if info.get("gender") != "male":
                    continue
                dates = info.get("dates") or []
                mdate = _parse_date(dates[0]) if dates else None
                if mdate is None or mdate.year < cutoff_year:
                    continue

                teams = info.get("teams") or []
                if len(teams) < 2:
                    continue

                # For T20Is, keep matches involving top 18 competitive nations to reduce associate noise
                if code == "T20I":
                    tset = {t.lower().strip() for t in teams}
                    if not tset.intersection(TOP_T20I_TEAMS):
                        continue

                seen_match_ids.add(mid)
                season = str(info.get("season") or mdate.year).strip()
                # Normalize split seasons like "2020/21" -> keep concise
                if len(season) > 12:
                    season = season[:12]
                seasons_seen.add(season)
                comp_matches += 1
                if comp_min_date is None or mdate < comp_min_date:
                    comp_min_date = mdate
                if comp_max_date is None or mdate > comp_max_date:
                    comp_max_date = mdate
                if global_max_date is None or mdate > global_max_date:
                    global_max_date = mdate

                venue_name = (info.get("venue") or "Unknown Venue").strip()
                city = (info.get("city") or "").strip() or None
                is_ind = _is_india_venue(venue_name, city, code)
                event = info.get("event") or {}
                stage = str(event.get("stage") or "").strip() or None
                is_ko = bool(stage and any(k in stage.lower() for k in KNOCKOUT_STAGES))

                reg_people: dict[str, str] = (info.get("registry") or {}).get("people") or {}
                players_by_team: dict[str, list[str]] = info.get("players") or {}

                # Register players appearing in XI
                team_lookup: dict[str, str] = {}
                per_match: dict[str, dict[str, Any]] = {}
                for tname, plist in players_by_team.items():
                    for pname in plist:
                        cid = reg_people.get(pname)
                        if not cid:
                            continue
                        team_lookup[cid] = tname
                        if cid not in player_meta:
                            reg = registry.by_id.get(cid)
                            player_meta[cid] = {
                                "cricsheet_id": cid,
                                "official_name": reg["name"] if reg else pname,
                                "unique_name": reg["unique_name"] if reg else pname,
                                "espn_id": reg["espn_id"] if reg else None,
                                "aliases": {pname},
                            }
                        else:
                            player_meta[cid]["aliases"].add(pname)
                        player_teams[cid].add(tname)
                        player_comps[cid].add(code)
                        if cid not in player_last_date or mdate > player_last_date[cid]:
                            player_last_date[cid] = mdate
                        per_match[cid] = {
                            "team": tname,
                            "bat_position": None,
                            "runs": 0, "balls_faced": 0, "fours": 0, "sixes": 0, "bat_dots": 0, "dismissed": False,
                            "pp_runs": 0, "pp_balls": 0, "pp_outs": 0,
                            "mid_runs": 0, "mid_balls": 0, "mid_outs": 0,
                            "death_runs": 0, "death_balls": 0, "death_outs": 0,
                            "chase_runs": 0, "chase_balls": 0, "chase_outs": 0,
                            "india_bat_runs": 0, "india_bat_balls": 0,
                            "pressure_bat_runs": 0, "pressure_bat_balls": 0,
                            "balls_bowled": 0, "runs_conceded": 0, "wickets": 0, "bowl_dots": 0,
                            "bowl_fours": 0, "bowl_sixes": 0, "wides": 0, "noballs": 0,
                            "pp_bowl_balls": 0, "pp_bowl_runs": 0, "pp_bowl_wkts": 0, "pp_bowl_dots": 0,
                            "mid_bowl_balls": 0, "mid_bowl_runs": 0, "mid_bowl_wkts": 0, "mid_bowl_dots": 0,
                            "death_bowl_balls": 0, "death_bowl_runs": 0, "death_bowl_wkts": 0, "death_bowl_dots": 0,
                            "india_bowl_balls": 0, "india_bowl_runs": 0, "india_bowl_wkts": 0,
                            "pressure_bowl_balls": 0, "pressure_bowl_runs": 0, "pressure_bowl_wkts": 0,
                            "catches": 0, "stumpings": 0,
                        }

                inn_totals = [(0, 0, 0), (0, 0, 0)]
                is_100 = comp["is_non_standard_format"]
                va = venue_agg[venue_name]
                va["city"] = va["city"] or city
                va["is_india"] = va["is_india"] or is_ind

                innings_list = data.get("innings") or []
                for inn_idx, inn in enumerate(innings_list[:2]):
                    if inn.get("super_over"):
                        continue
                    is_chase = inn_idx == 1
                    bat_order: list[str] = []
                    inn_runs = 0
                    inn_wkts = 0
                    inn_balls = 0

                    for ov in inn.get("overs") or []:
                        ov_num = int(ov.get("over", 0))
                        # Phase definition: standard T20 (0-5 PP, 6-14 Mid, 15-19 Death)
                        # 100-ball (0-4 PP, 5-14 Mid, 15-19 Death) kept separate anyway
                        if ov_num <= (4 if is_100 else 5):
                            phase = "pp"
                        elif ov_num <= 14:
                            phase = "mid"
                        else:
                            phase = "death"

                        for dlv in ov.get("deliveries") or []:
                            bat_name = dlv.get("batter")
                            ns_name = dlv.get("non_striker")
                            bowl_name = dlv.get("bowler")
                            bat_cid = reg_people.get(bat_name) if bat_name else None
                            ns_cid = reg_people.get(ns_name) if ns_name else None
                            bowl_cid = reg_people.get(bowl_name) if bowl_name else None

                            for b_c in (bat_cid, ns_cid):
                                if b_c and b_c not in bat_order:
                                    bat_order.append(b_c)
                                    if b_c in per_match and per_match[b_c]["bat_position"] is None:
                                        per_match[b_c]["bat_position"] = len(bat_order)

                            runs_obj = dlv.get("runs") or {}
                            r_bat = int(runs_obj.get("batter", 0))
                            r_tot = int(runs_obj.get("total", 0))
                            extras = dlv.get("extras") or {}
                            wides = int(extras.get("wides", 0))
                            noballs = int(extras.get("noballs", 0))
                            byes = int(extras.get("byes", 0))
                            legbyes = int(extras.get("legbyes", 0))
                            penalty = int(extras.get("penalty", 0))

                            is_legal = (wides == 0 and noballs == 0)
                            is_ball_faced = (wides == 0)
                            bowl_runs = r_tot - byes - legbyes - penalty
                            inn_runs += r_tot
                            if is_legal:
                                inn_balls += 1

                            is_four = r_bat == 4
                            is_six = r_bat == 6
                            is_bat_dot = is_ball_faced and r_bat == 0
                            is_bowl_dot = is_legal and bowl_runs == 0

                            if not is_100 and is_legal:
                                va["tot_b"] += 1
                                va["tot_r"] += r_tot
                                va[f"{phase if phase != 'death' else 'd'}_b"] += 1
                                va[f"{phase if phase != 'death' else 'd'}_r"] += r_tot
                                if is_four or is_six:
                                    va["bnd"] += 1

                            # Batter stats
                            if bat_cid and bat_cid in per_match:
                                pm = per_match[bat_cid]
                                pm["runs"] += r_bat
                                if is_ball_faced:
                                    pm["balls_faced"] += 1
                                    pm[f"{phase}_balls"] += 1
                                    if is_chase:
                                        pm["chase_balls"] += 1
                                    if is_ind:
                                        pm["india_bat_balls"] += 1
                                    if is_ko:
                                        pm["pressure_bat_balls"] += 1
                                pm[f"{phase}_runs"] += r_bat
                                if is_chase:
                                    pm["chase_runs"] += r_bat
                                if is_ind:
                                    pm["india_bat_runs"] += r_bat
                                if is_ko:
                                    pm["pressure_bat_runs"] += r_bat
                                if is_four:
                                    pm["fours"] += 1
                                if is_six:
                                    pm["sixes"] += 1
                                if is_bat_dot:
                                    pm["bat_dots"] += 1

                            # Bowler stats
                            if bowl_cid and bowl_cid in per_match:
                                bm = per_match[bowl_cid]
                                bm["runs_conceded"] += bowl_runs
                                bm[f"{phase}_bowl_runs"] += bowl_runs
                                if is_legal:
                                    bm["balls_bowled"] += 1
                                    bm[f"{phase}_bowl_balls"] += 1
                                    if is_ind:
                                        bm["india_bowl_balls"] += 1
                                    if is_ko:
                                        bm["pressure_bowl_balls"] += 1
                                if is_bowl_dot:
                                    bm["bowl_dots"] += 1
                                    bm[f"{phase}_bowl_dots"] += 1
                                if is_four:
                                    bm["bowl_fours"] += 1
                                if is_six:
                                    bm["bowl_sixes"] += 1
                                if wides:
                                    bm["wides"] += wides
                                if noballs:
                                    bm["noballs"] += noballs
                                if is_ind:
                                    bm["india_bowl_runs"] += bowl_runs
                                if is_ko:
                                    bm["pressure_bowl_runs"] += bowl_runs

                            # Wickets
                            wkt_credited = False
                            for w in dlv.get("wickets") or []:
                                inn_wkts += 1
                                kind = (w.get("kind") or "").lower()
                                out_name = w.get("player_out")
                                out_cid = reg_people.get(out_name) if out_name else None
                                if out_cid and out_cid in per_match and kind not in NON_BATTER_DISMISSALS:
                                    per_match[out_cid]["dismissed"] = True
                                    per_match[out_cid][f"{phase}_outs"] += 1
                                    if is_chase:
                                        per_match[out_cid]["chase_outs"] += 1
                                if bowl_cid and bowl_cid in per_match and kind in BOWLER_WICKET_KINDS:
                                    per_match[bowl_cid]["wickets"] += 1
                                    per_match[bowl_cid][f"{phase}_bowl_wkts"] += 1
                                    if is_ind:
                                        per_match[bowl_cid]["india_bowl_wkts"] += 1
                                    if is_ko:
                                        per_match[bowl_cid]["pressure_bowl_wkts"] += 1
                                    wkt_credited = True
                                for fld in w.get("fielders") or []:
                                    fname_fld = fld.get("name")
                                    fcid = reg_people.get(fname_fld) if fname_fld else None
                                    if not fcid:
                                        continue
                                    if kind == "stumped":
                                        player_stumpings[fcid] += 1
                                        player_wk_signals[fcid] += 5
                                        if fcid in per_match:
                                            per_match[fcid]["stumpings"] += 1
                                    elif kind == "caught":
                                        player_catches[fcid] += 1
                                        if fcid in per_match:
                                            per_match[fcid]["catches"] += 1

                            # Head-to-head matchups for major T20 competitions (2020+)
                            if (
                                not is_100
                                and mdate.year >= 2020
                                and code in ("IPL", "T20I", "SA20", "BBL", "CPL", "PSL", "ILT20", "MLC")
                                and bat_cid
                                and bowl_cid
                                and is_ball_faced
                            ):
                                mk = (bat_cid, bowl_cid)
                                arr = matchups.get(mk)
                                if arr is None:
                                    arr = [0, 0, 0, 0, 0, 0]
                                    matchups[mk] = arr
                                arr[0] += 1
                                arr[1] += r_bat
                                if wkt_credited:
                                    arr[2] += 1
                                if is_bat_dot:
                                    arr[3] += 1
                                if is_four:
                                    arr[4] += 1
                                if is_six:
                                    arr[5] += 1

                    inn_totals[inn_idx] = (inn_runs, inn_wkts, inn_balls)

                outcome = info.get("outcome") or {}
                winner = outcome.get("winner")
                by = outcome.get("by") or {}
                result_type = "normal"
                if outcome.get("result") == "tie":
                    result_type = "tie"
                elif outcome.get("result") == "no result":
                    result_type = "no_result"
                elif outcome.get("method") == "D/L":
                    result_type = "dls"

                if not is_100 and len(innings_list) >= 2 and inn_totals[0][2] >= 108:
                    va["matches"] += 1
                    va["inn1"].append(inn_totals[0][0])
                    va["inn2"].append(inn_totals[1][0])
                    if winner and result_type == "normal":
                        va["chase_total"] += 1
                        if "wickets" in by:
                            va["chase_wins"] += 1

                toss = info.get("toss") or {}
                pom = info.get("player_of_match") or []
                all_matches_to_store.append({
                    "cricsheet_match_id": mid,
                    "competition_code": code,
                    "season": season,
                    "match_date": mdate,
                    "venue_name": venue_name,
                    "team1": teams[0],
                    "team2": teams[1],
                    "toss_winner": toss.get("winner"),
                    "toss_decision": toss.get("decision"),
                    "winner": winner,
                    "win_by_runs": by.get("runs"),
                    "win_by_wickets": by.get("wickets"),
                    "result_type": result_type,
                    "stage": stage,
                    "is_knockout": is_ko,
                    "is_india": is_ind,
                    "inn1": inn_totals[0],
                    "inn2": inn_totals[1],
                    "pom": pom[0] if pom else None,
                })

                # Merge per-match player stats into comp-season buckets & keep recent/IPL match records
                keep_perf = (code == "IPL" and mdate.year >= 2021) or (mdate.year >= 2024)
                for cid, pm in per_match.items():
                    _merge_match_into_bucket(comp_season_buckets[(cid, code, season)], pm)
                    if keep_perf:
                        player_match_records.append({
                            "cid": cid,
                            "cricsheet_match_id": mid,
                            "competition_code": code,
                            "season": season,
                            "match_date": mdate,
                            "team": pm["team"],
                            "is_india": is_ind,
                            "is_knockout": is_ko,
                            "bat_position": pm["bat_position"],
                            "runs_scored": pm["runs"],
                            "balls_faced": pm["balls_faced"],
                            "fours": pm["fours"],
                            "sixes": pm["sixes"],
                            "dismissed": pm["dismissed"],
                            "balls_bowled": pm["balls_bowled"],
                            "runs_conceded": pm["runs_conceded"],
                            "wickets": pm["wickets"],
                            "catches": pm["catches"],
                            "stumpings": pm["stumpings"],
                        })

        s_sorted = sorted(seasons_seen)
        s_range = f"{s_sorted[0]}–{s_sorted[-1]}" if len(s_sorted) > 1 else (s_sorted[0] if s_sorted else None)
        source_summaries.append({
            "code": f"cricsheet_{code.lower()}",
            "name": f"Cricsheet — {comp['name']}",
            "source_url": comp["source_url"],
            "competition": comp["name"],
            "season_range": s_range,
            "format_type": comp["format_type"],
            "statistical_cutoff_date": comp_max_date,
            "reliability_score": 0.99,
            "license": "ODC-By 1.0 (Open Data Commons Attribution License)",
            "verification_status": "verified",
            "matches_ingested": comp_matches,
            "missing_data_notes": (
                "Cricsheet ball-by-ball JSON omits player DOB, batting hand, bowling arm/type (pace vs spin), "
                "official auction prices, and injury status. These fields remain NULL unless supplied by a verified source."
                + (" Non-standard 100-ball format stored separately and never mixed with T20 totals." if comp["is_non_standard_format"] else "")
            ),
            "checksum_sha256": sha,
        })
        logger.info("Parsed %s: %d matches (cutoff %s)", code, comp_matches, comp_max_date)

    # Record people register metadata source
    if people_csv.exists():
        source_summaries.append({
            "code": "cricsheet_people",
            "name": "Cricsheet People Register (Identity Crosswalk)",
            "source_url": "https://cricsheet.org/register/people.csv",
            "competition": "Global Identity Registry",
            "season_range": "All-time",
            "format_type": "Metadata",
            "statistical_cutoff_date": global_max_date,
            "reliability_score": 0.99,
            "license": "ODC-By 1.0",
            "verification_status": "verified",
            "matches_ingested": len(registry.by_id),
            "missing_data_notes": "Provides canonical unique player IDs and external source crosswalk keys (e.g. ESPNcricinfo ID).",
            "checksum_sha256": _sha256_file(people_csv),
        })

    if progress_cb:
        progress_cb(68.0, f"Saving {len(all_matches_to_store)} matches and {len(player_meta)} players to database")

    # Filter to relevant player pool (played IPL, OR SMAT, OR >=3 T20/T20I matches since 2022)
    # Wait: keep ALL players appearing in ingested matches for complete factual integrity!
    # Clear old match/stat tables cleanly (preserve auction sessions)
    db.query(PlayerMatchPerformance).delete()
    db.query(PlayerMatchup).delete()
    db.query(PlayerSeasonStat).delete()
    db.query(PlayerCompetitionStat).delete()
    db.query(DataConflict).delete()
    db.query(Match).delete()
    db.query(Venue).delete()
    db.query(DataSource).delete()
    db.commit()

    # Upsert DataSources
    for ss in source_summaries:
        db.add(DataSource(**ss))
    db.commit()

    # Upsert Venues
    import numpy as np
    venue_id_map: dict[str, int] = {}
    for vname, va in venue_agg.items():
        avg1 = round(float(np.mean(va["inn1"])), 1) if va["inn1"] else None
        avg2 = round(float(np.mean(va["inn2"])), 1) if va["inn2"] else None
        avg_rr = round(va["tot_r"] * 6.0 / va["tot_b"], 2) if va["tot_b"] > 0 else None
        pp_rr = round(va["pp_r"] * 6.0 / va["pp_b"], 2) if va["pp_b"] > 0 else None
        mid_rr = round(va["mid_r"] * 6.0 / va["mid_b"], 2) if va["mid_b"] > 0 else None
        d_rr = round(va["d_r"] * 6.0 / va["d_b"], 2) if va["d_b"] > 0 else None
        b_pct = round(va["bnd"] * 100.0 / va["tot_b"], 2) if va["tot_b"] > 0 else None
        ch_pct = round(va["chase_wins"] * 100.0 / va["chase_total"], 1) if va["chase_total"] > 0 else None
        tag = "balanced"
        if avg1 is not None:
            if avg1 >= 180:
                tag = "high_scoring"
            elif avg1 <= 152:
                tag = "low_scoring"
            elif ch_pct is not None and ch_pct >= 58:
                tag = "chasing_friendly"
        v = Venue(
            name=vname,
            city=va["city"],
            is_india=va["is_india"],
            matches_count=va["matches"],
            avg_first_innings_score=avg1,
            avg_second_innings_score=avg2,
            avg_run_rate=avg_rr,
            chase_win_pct=ch_pct,
            pp_run_rate=pp_rr,
            mid_run_rate=mid_rr,
            death_run_rate=d_rr,
            boundary_pct=b_pct,
            profile_tag=tag,
        )
        db.add(v)
        db.flush()
        venue_id_map[vname] = v.id
    db.commit()

    # Bulk insert Matches
    match_objs = []
    for m in all_matches_to_store:
        match_objs.append(Match(
            cricsheet_match_id=m["cricsheet_match_id"],
            competition_code=m["competition_code"],
            season=m["season"],
            match_date=m["match_date"],
            venue_id=venue_id_map.get(m["venue_name"]),
            team1=m["team1"],
            team2=m["team2"],
            toss_winner=m["toss_winner"],
            toss_decision=m["toss_decision"],
            winner=m["winner"],
            win_by_runs=m["win_by_runs"],
            win_by_wickets=m["win_by_wickets"],
            result_type=m["result_type"],
            stage=m["stage"],
            is_knockout=m["is_knockout"],
            is_india=m["is_india"],
            innings1_runs=m["inn1"][0],
            innings1_wickets=m["inn1"][1],
            innings1_balls=m["inn1"][2],
            innings2_runs=m["inn2"][0] if m["inn2"][2] > 0 else None,
            innings2_wickets=m["inn2"][1] if m["inn2"][2] > 0 else None,
            innings2_balls=m["inn2"][2] if m["inn2"][2] > 0 else None,
            player_of_match=m["pom"],
            source_code=f"cricsheet_{m['competition_code'].lower()}",
        ))
    db.bulk_save_objects(match_objs)
    db.commit()
    match_id_map = dict(db.query(Match.cricsheet_match_id, Match.id).all())

    # Upsert Players (preserving IDs for any existing cricsheet_id)
    existing_players = {p.cricsheet_id: p for p in db.query(Player).filter(Player.cricsheet_id.isnot(None)).all()}
    used_uniques = {p.unique_name for p in existing_players.values()}
    cutoff = global_max_date or date.today()
    recent_cutoff = cutoff - timedelta(days=365)

    for cid, meta in player_meta.items():
        comps = player_comps[cid]
        teams = player_teams[cid]
        is_ind, nat, nat_src = infer_indian_status(meta["official_name"], teams, comps)
        is_capped = True if "T20I" in comps else (False if "SMAT" in comps else None)
        cap_src = "cricsheet_t20i_participation" if is_capped is True else ("cricsheet_smat_no_t20i_record" if is_capped is False else None)
        is_wk = player_stumpings[cid] >= 1 or player_wk_signals[cid] >= 5
        ldate = player_last_date.get(cid)
        is_active = bool(ldate and ldate >= recent_cutoff)

        missing = ["date_of_birth", "batting_hand", "bowling_style", "pace_vs_spin_splits", "injury_status"]
        if not nat:
            missing.append("nationality")
        if is_capped is None:
            missing.append("capped_status")

        src_refs = sorted({f"cricsheet_{c.lower()}" for c in comps})
        if cid in existing_players:
            p = existing_players[cid]
            p.official_name = meta["official_name"]
            p.espn_id = p.espn_id or meta["espn_id"]
            p.is_indian = is_ind
            p.is_overseas = not is_ind
            p.nationality = p.nationality or nat
            if p.is_capped is None:
                p.is_capped = is_capped
                p.capped_status_source = cap_src
            p.is_wicketkeeper = p.is_wicketkeeper or is_wk
            p.is_active_recent = is_active
            p.last_match_date = ldate
            p.missing_fields = missing
            p.source_references = src_refs
        else:
            uname = meta["unique_name"]
            if uname in used_uniques:
                uname = f"{uname} ({cid[:6]})"
            used_uniques.add(uname)
            p = Player(
                cricsheet_id=cid,
                espn_id=meta["espn_id"],
                official_name=meta["official_name"],
                unique_name=uname,
                nationality=nat,
                is_indian=is_ind,
                is_overseas=not is_ind,
                is_capped=is_capped,
                capped_status_source=cap_src,
                is_wicketkeeper=is_wk,
                is_active_recent=is_active,
                last_match_date=ldate,
                missing_fields=missing,
                source_references=src_refs,
            )
            db.add(p)
    db.commit()

    cid_to_pid: dict[str, int] = dict(db.query(Player.cricsheet_id, Player.id).filter(Player.cricsheet_id.isnot(None)).all())

    # Insert Aliases
    db.query(PlayerAlias).delete()
    alias_objs = []
    seen_aliases: set[tuple[int, str]] = set()
    for cid, meta in player_meta.items():
        pid = cid_to_pid.get(cid)
        if not pid:
            continue
        for aname in meta["aliases"] | {meta["official_name"], meta["unique_name"]}:
            nrm = normalize_name(aname)
            if not nrm or (pid, nrm) in seen_aliases:
                continue
            seen_aliases.add((pid, nrm))
            alias_objs.append(PlayerAlias(player_id=pid, alias_name=aname, normalized_alias=nrm, source="cricsheet"))
    db.bulk_save_objects(alias_objs)
    db.commit()

    # Detect duplicate/similar player names and record transparent conflicts
    all_p_dicts = [
        {"official_name": m["official_name"], "unique_name": m["unique_name"], "cricsheet_id": cid}
        for cid, m in player_meta.items()
    ]
    sim_conflicts = detect_similar_player_clusters(all_p_dicts)
    if sim_conflicts:
        db.bulk_save_objects([DataConflict(**c) for c in sim_conflicts[:500]])
        db.commit()

    if progress_cb:
        progress_cb(80.0, "Computing competition, season, and phase-wise aggregates")

    # Determine last 3 completed IPL seasons
    ipl_seasons = sorted({s for (_, c, s) in comp_season_buckets if c == "IPL"}, reverse=True)
    last_3_ipl_seasons = set(ipl_seasons[:3])

    # Build PlayerSeasonStat and PlayerCompetitionStat window aggregates
    player_comp_agg: dict[tuple[str, str], dict[str, Any]] = defaultdict(_new_stat_bucket)
    player_window_agg: dict[tuple[str, str], dict[str, Any]] = defaultdict(_new_stat_bucket)
    season_stat_rows: list[PlayerSeasonStat] = []

    for (cid, code, season), b in comp_season_buckets.items():
        pid = cid_to_pid.get(cid)
        if not pid:
            continue
        comp_info = COMP_BY_CODE[code]
        is_100 = comp_info["is_non_standard_format"]
        fm = _finalize_bucket_metrics(b)
        season_stat_rows.append(PlayerSeasonStat(
            player_id=pid,
            competition_code=code,
            season=season,
            matches=fm["matches"],
            runs=fm["runs"],
            balls_faced=fm["balls_faced"],
            dismissals=fm["dismissals"],
            bat_sr=fm["bat_sr"],
            bat_avg=fm["bat_avg"],
            wickets=fm["wickets"],
            balls_bowled=fm["balls_bowled"],
            runs_conceded=fm["runs_conceded"],
            bowl_econ=fm["bowl_econ"],
        ))
        # Merge into per-competition bucket
        dst_c = player_comp_agg[(cid, code)]
        _add_buckets(dst_c, b)

        if is_100:
            _add_buckets(player_window_agg[(cid, "hundred")], b)
            continue

        # Standard T20 windows
        _add_buckets(player_window_agg[(cid, "career_t20")], b)
        if code == "IPL" and season in last_3_ipl_seasons:
            _add_buckets(player_window_agg[(cid, "ipl_last3")], b)
        elif code == "T20I":
            _add_buckets(player_window_agg[(cid, "international_t20")], b)
        elif code != "IPL":
            _add_buckets(player_window_agg[(cid, "other_t20")], b)

    # Compute true rolling last-12-months T20 window directly from player_match_records!
    # First save player_match_records (which has >=2024 for all comps, well covering last 12 months)
    perf_objs = []
    for r in player_match_records:
        pid = cid_to_pid.get(r["cid"])
        mid_db = match_id_map.get(r["cricsheet_match_id"])
        if not pid or not mid_db:
            continue
        perf_objs.append(PlayerMatchPerformance(
            player_id=pid,
            match_id=mid_db,
            competition_code=r["competition_code"],
            season=r["season"],
            match_date=r["match_date"],
            team=r["team"],
            is_india=r["is_india"],
            is_knockout=r["is_knockout"],
            bat_position=r["bat_position"],
            runs_scored=r["runs_scored"],
            balls_faced=r["balls_faced"],
            fours=r["fours"],
            sixes=r["sixes"],
            dismissed=r["dismissed"],
            balls_bowled=r["balls_bowled"],
            runs_conceded=r["runs_conceded"],
            wickets=r["wickets"],
            catches=r["catches"],
            stumpings=r["stumpings"],
            wk_inferred=(r["stumpings"] > 0),
        ))
    # Batch insert performances in chunks for speed
    for i in range(0, len(perf_objs), 5000):
        db.bulk_save_objects(perf_objs[i:i + 5000])
    db.commit()

    # Exact recent 12-month bucket from raw match records (T20 only, excluding The Hundred)
    for r in player_match_records:
        if r["match_date"] and r["match_date"] >= recent_cutoff and r["competition_code"] != "HUNDRED":
            b = player_window_agg[(r["cid"], "recent_12m")]
            b["matches"] += 1
            if r["balls_faced"] > 0 or r["dismissed"]:
                b["bat_innings"] += 1
                b["runs"] += r["runs_scored"]
                b["balls_faced"] += r["balls_faced"]
                b["fours"] += r["fours"]
                b["sixes"] += r["sixes"]
                b["innings_runs"].append(r["runs_scored"])
                if r["runs_scored"] > b["highest_score"]:
                    b["highest_score"] = r["runs_scored"]
                if 50 <= r["runs_scored"] < 100:
                    b["fifties"] += 1
                elif r["runs_scored"] >= 100:
                    b["hundreds"] += 1
                if r["dismissed"]:
                    b["dismissals"] += 1
                else:
                    b["not_outs"] += 1
                if r["bat_position"] is not None:
                    b["pos_sum"] += r["bat_position"]
                    b["pos_count"] += 1
            if r["balls_bowled"] > 0:
                b["bowl_innings"] += 1
                b["balls_bowled"] += r["balls_bowled"]
                b["runs_conceded"] += r["runs_conceded"]
                b["wickets"] += r["wickets"]
                b["match_wkts"].append(r["wickets"])

    for i in range(0, len(season_stat_rows), 5000):
        db.bulk_save_objects(season_stat_rows[i:i + 5000])
    db.commit()

    comp_stat_rows: list[PlayerCompetitionStat] = []
    for (cid, code), b in player_comp_agg.items():
        pid = cid_to_pid.get(cid)
        if not pid:
            continue
        fm = _finalize_bucket_metrics(b)
        comp_stat_rows.append(PlayerCompetitionStat(
            player_id=pid,
            competition_code=code,
            window_type=f"comp:{code}",
            format_type=COMP_BY_CODE[code]["format_type"],
            cutoff_date=cutoff,
            source_code=f"cricsheet_{code.lower()}",
            **fm,
        ))
    for (cid, wtype), b in player_window_agg.items():
        pid = cid_to_pid.get(cid)
        if not pid:
            continue
        fm = _finalize_bucket_metrics(b)
        comp_stat_rows.append(PlayerCompetitionStat(
            player_id=pid,
            competition_code="ALL",
            window_type=wtype,
            format_type="100-ball" if wtype == "hundred" else "T20",
            cutoff_date=cutoff,
            source_code="cricsheet_aggregated",
            **fm,
        ))

    for i in range(0, len(comp_stat_rows), 5000):
        db.bulk_save_objects(comp_stat_rows[i:i + 5000])
    db.commit()

    # Save head-to-head matchups (>= 6 balls to keep table high-signal & compact)
    matchup_objs = []
    for (bcid, ocid), arr in matchups.items():
        if arr[0] < 6:
            continue
        bpid = cid_to_pid.get(bcid)
        opid = cid_to_pid.get(ocid)
        if bpid and opid:
            matchup_objs.append(PlayerMatchup(
                batter_id=bpid,
                bowler_id=opid,
                balls=arr[0], runs=arr[1], dismissals=arr[2], dots=arr[3], fours=arr[4], sixes=arr[5],
            ))
    for i in range(0, len(matchup_objs), 5000):
        db.bulk_save_objects(matchup_objs[i:i + 5000])
    db.commit()

    if progress_cb:
        progress_cb(95.0, "Ingestion complete")

    return {
        "matches_ingested": len(all_matches_to_store),
        "players_ingested": len(cid_to_pid),
        "venues_ingested": len(venue_id_map),
        "sources_ingested": len(source_summaries),
        "matchups_ingested": len(matchup_objs),
        "similar_name_conflicts": len(sim_conflicts),
        "statistical_cutoff_date": str(cutoff),
        "last_3_ipl_seasons": sorted(last_3_ipl_seasons),
    }


def _add_buckets(dst: dict[str, Any], src: dict[str, Any]) -> None:
    dst["innings_runs"].extend(src["innings_runs"])
    dst["match_wkts"].extend(src["match_wkts"])
    if src["highest_score"] > dst["highest_score"]:
        dst["highest_score"] = src["highest_score"]
    for k, v in src.items():
        if k in ("innings_runs", "match_wkts", "highest_score"):
            continue
        dst[k] += v
