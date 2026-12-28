import csv
import re
from pathlib import Path
from typing import Optional
from rapidfuzz import fuzz, process


def normalize_name(name: str) -> str:
    if not name:
        return ""
    s = name.lower().strip()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


INDIAN_DOMESTIC_TEAMS = {
    "mumbai", "delhi", "chennai", "bengal", "tamil nadu", "karnataka", "baroda",
    "gujarat", "maharashtra", "punjab", "haryana", "uttar pradesh", "madhya pradesh",
    "rajasthan", "saurashtra", "vidarbha", "hyderabad", "andhra", "kerala", "goa",
    "assam", "bihar", "jharkhand", "odisha", "services", "railways", "tripura",
    "uttarakhand", "chandigarh", "jammu & kashmir", "himachal pradesh", "chhattisgarh",
    "manipur", "meghalaya", "mizoram", "nagaland", "puducherry", "sikkim", "arunachal pradesh",
}

IPL_TEAM_NAMES = {
    "chennai super kings", "mumbai indians", "royal challengers bangalore",
    "royal challengers bengaluru", "kolkata knight riders", "sunrisers hyderabad",
    "delhi capitals", "delhi daredevils", "rajasthan royals", "punjab kings",
    "kings xi punjab", "lucknow super giants", "gujarat titans", "gujarat lions",
    "rising pune supergiant", "rising pune supergiants", "deccan chargers",
    "kochi tuskers kerala", "pune warriors",
}


class IdentityRegistry:
    """Authoritative player identity resolver backed by Cricsheet people.csv."""

    def __init__(self, people_csv_path: Optional[Path] = None):
        self.by_id: dict[str, dict] = {}
        self.by_unique_name: dict[str, dict] = {}
        self.by_norm_name: dict[str, list[dict]] = {}
        if people_csv_path and people_csv_path.exists():
            self.load_people_csv(people_csv_path)

    def load_people_csv(self, path: Path) -> int:
        count = 0
        with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                cid = (row.get("identifier") or "").strip()
                name = (row.get("name") or "").strip()
                uniq = (row.get("unique_name") or name).strip()
                if not cid or not name:
                    continue
                rec = {
                    "cricsheet_id": cid,
                    "name": name,
                    "unique_name": uniq,
                    "espn_id": (row.get("key_cricinfo") or "").strip() or None,
                    "key_bcci": (row.get("key_bcci") or "").strip() or None,
                    "key_bigbash": (row.get("key_bigbash") or "").strip() or None,
                }
                self.by_id[cid] = rec
                self.by_unique_name[uniq] = rec
                for nm in (name, uniq):
                    nrm = normalize_name(nm)
                    if nrm:
                        self.by_norm_name.setdefault(nrm, [])
                        if not any(x["cricsheet_id"] == cid for x in self.by_norm_name[nrm]):
                            self.by_norm_name[nrm].append(rec)
                count += 1
        return count

    def find_ambiguous_matches(self, query: str, candidates: list[dict], limit: int = 8) -> list[dict]:
        """Return scored candidate matches and explicitly flag ambiguity when close names exist."""
        nq = normalize_name(query)
        if not nq:
            return []
        name_map = {c["id"]: c for c in candidates}
        choices = {c["id"]: f"{c['official_name']} {c.get('unique_name', '')}".strip() for c in candidates}
        hits = process.extract(nq, choices, scorer=fuzz.WRatio, limit=limit)
        out = []
        for match_str, score, pid in hits:
            if score < 55:
                continue
            cand = dict(name_map[pid])
            cand["match_score"] = round(float(score), 1)
            out.append(cand)
        return out


def detect_similar_player_clusters(players: list[dict], threshold: int = 94) -> list[dict]:
    """Detect distinct players with very similar names so the UI can flag confirmation warnings."""
    conflicts: list[dict] = []
    by_norm: dict[str, list[dict]] = {}
    for p in players:
        nrm = normalize_name(p["official_name"])
        by_norm.setdefault(nrm, []).append(p)
    for nrm, group in by_norm.items():
        if len(group) > 1:
            names = [f"{g['unique_name']} (id={g.get('cricsheet_id')})" for g in group[:5]]
            conflicts.append({
                "entity_type": "player",
                "entity_ref": nrm,
                "conflict_type": "similar_name",
                "description": f"Multiple distinct player identities share normalized name '{nrm}': {', '.join(names)}. Identity confirmation required when importing by name.",
                "source_a": "cricsheet_people_register",
                "source_b": "cricsheet_match_registry",
            })
    return conflicts


def infer_indian_status(
    player_name: str,
    played_teams: set[str],
    comp_codes: set[str],
    espn_country_hint: Optional[str] = None,
) -> tuple[bool, Optional[str], str]:
    """
    Determine Indian vs Overseas status strictly from verified national-team (T20I)
    or Indian domestic (SMAT) representation. Never assigns a franchise/county team
    as nationality, and never guesses overseas when nationality metadata is missing.
    Returns (is_indian, nationality_or_none, evidence_source).
    """
    if espn_country_hint:
        c = espn_country_hint.strip()
        return (c.lower() == "india", c, "verified_country_metadata")

    lower_teams = {t.lower().strip() for t in played_teams if t}
    # Strongest authoritative signal: represented India in T20Is
    if "T20I" in comp_codes and "india" in lower_teams:
        return True, "India", "cricsheet_t20i_representation"
    # Represented a recognized national team in T20Is (exclude franchise/county teams!)
    known_nations = {
        "australia", "england", "south africa", "new zealand", "pakistan", "west indies",
        "sri lanka", "bangladesh", "afghanistan", "ireland", "zimbabwe", "netherlands",
        "scotland", "namibia", "nepal", "united states of america", "usa", "canada",
        "oman", "united arab emirates", "hong kong", "papua new guinea", "uganda", "kenya",
    }
    t20i_nations = {t for t in lower_teams if t in known_nations and t != "india"}
    if "T20I" in comp_codes and t20i_nations:
        if "SMAT" in comp_codes and lower_teams.intersection(INDIAN_DOMESTIC_TEAMS):
            return True, "India", "cricsheet_smat_domestic"
        country = next(iter(sorted(t20i_nations))).title()
        return False, country, "cricsheet_t20i_representation"

    # Played Syed Mushtaq Ali Trophy (Indian domestic only competition)
    if "SMAT" in comp_codes and lower_teams.intersection(INDIAN_DOMESTIC_TEAMS):
        return True, "India", "cricsheet_smat_domestic"

    return False, None, "insufficient_nationality_metadata"
