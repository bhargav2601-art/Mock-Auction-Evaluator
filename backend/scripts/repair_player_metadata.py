"""
Repairs verified player nationalities & Indian/overseas flags strictly from official
Cricsheet archives (t20s_male_json.zip ALL years + sma_json.zip ALL years).
Removes bogus franchise/county names (e.g. 'Abu Dhabi Knight Riders', 'Barbados Royals',
'Hampshire') previously stored in players.nationality. Zero fabricated metadata.
"""
import json
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import RAW_DATA_DIR
from app.database import SessionLocal
from app.models import Player
from app.services.identity_resolver import INDIAN_DOMESTIC_TEAMS

# Official national teams (excludes franchise/county/regional teams)
KNOWN_NATIONAL_COUNTRIES = {
    "india": "India",
    "australia": "Australia",
    "england": "England",
    "south africa": "South Africa",
    "new zealand": "New Zealand",
    "pakistan": "Pakistan",
    "west indies": "West Indies",
    "sri lanka": "Sri Lanka",
    "bangladesh": "Bangladesh",
    "afghanistan": "Afghanistan",
    "ireland": "Ireland",
    "zimbabwe": "Zimbabwe",
    "netherlands": "Netherlands",
    "scotland": "Scotland",
    "namibia": "Namibia",
    "nepal": "Nepal",
    "united states of america": "United States of America",
    "usa": "United States of America",
    "canada": "Canada",
    "oman": "Oman",
    "united arab emirates": "United Arab Emirates",
    "hong kong": "Hong Kong",
    "papua new guinea": "Papua New Guinea",
    "uganda": "Uganda",
    "kenya": "Kenya",
    "bermuda": "Bermuda",
    "jersey": "Jersey",
    "italy": "Italy",
    "germany": "Germany",
    "malaysia": "Malaysia",
    "singapore": "Singapore",
    "qatar": "Qatar",
    "kuwait": "Kuwait",
    "japan": "Japan",
    "nigeria": "Nigeria",
    "tanzania": "Tanzania",
    "rwanda": "Rwanda",
    "denmark": "Denmark",
    "austria": "Austria",
    "bahrain": "Bahrain",
    "bahamas": "Bahamas",
    "belize": "Belize",
    "botswana": "Botswana",
    "argentina": "Argentina",
    "ghana": "Ghana",
    "guernsey": "Guernsey",
    "malawi": "Malawi",
    "gambia": "Gambia",
    "cayman islands": "Cayman Islands",
    "china": "China",
}


def main() -> None:
    base = RAW_DATA_DIR / "cricsheet"
    t20i_zip = base / "t20s_male_json.zip"
    smat_zip = base / "sma_json.zip"

    nat_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    smat_india: set[str] = set()

    if t20i_zip.exists():
        print("Scanning ALL years of t20s_male_json.zip for verified national team representation...", flush=True)
        with zipfile.ZipFile(t20i_zip, "r") as zf:
            for fn in zf.namelist():
                if not fn.endswith(".json"):
                    continue
                try:
                    info = json.loads(zf.read(fn)).get("info", {})
                except Exception:
                    continue
                if info.get("gender") != "male":
                    continue
                reg = (info.get("registry") or {}).get("people") or {}
                for tname, plist in (info.get("players") or {}).items():
                    canon = KNOWN_NATIONAL_COUNTRIES.get(tname.lower().strip())
                    if not canon:
                        continue
                    for pname in plist:
                        cid = reg.get(pname)
                        if cid:
                            nat_counts[cid][canon] += 1

    if smat_zip.exists():
        print("Scanning ALL years of sma_json.zip for verified Indian domestic representation...", flush=True)
        with zipfile.ZipFile(smat_zip, "r") as zf:
            for fn in zf.namelist():
                if not fn.endswith(".json"):
                    continue
                try:
                    info = json.loads(zf.read(fn)).get("info", {})
                except Exception:
                    continue
                if info.get("gender") != "male":
                    continue
                reg = (info.get("registry") or {}).get("people") or {}
                for tname, plist in (info.get("players") or {}).items():
                    if tname.lower().strip() in INDIAN_DOMESTIC_TEAMS:
                        for pname in plist:
                            cid = reg.get(pname)
                            if cid:
                                smat_india.add(cid)

    db = SessionLocal()
    try:
        players = db.query(Player).all()
        fixed_nat = 0
        cleared_bogus = 0
        fixed_os = 0

        for p in players:
            cid = p.cricsheet_id
            old_nat = p.nationality
            old_os = p.is_overseas
            old_ind = p.is_indian

            verified_nat = None
            if cid and cid in nat_counts:
                # Most frequent verified national team
                verified_nat = max(nat_counts[cid].items(), key=lambda kv: kv[1])[0]
            elif cid and cid in smat_india:
                verified_nat = "India"

            if verified_nat:
                p.nationality = verified_nat
                p.is_indian = (verified_nat == "India")
                p.is_overseas = not p.is_indian
                if verified_nat == "India" and p.is_capped is None and cid not in nat_counts:
                    p.is_capped = False
                    p.capped_status_source = "cricsheet_smat_no_t20i_record"
                elif cid in nat_counts and p.is_capped is not True:
                    p.is_capped = True
                    p.capped_status_source = "cricsheet_t20i_representation"
                if old_nat != verified_nat:
                    fixed_nat += 1
            else:
                # Remove bogus franchise/county names; do NOT assume overseas when nationality is genuinely unknown!
                if old_nat and old_nat.lower().strip() not in KNOWN_NATIONAL_COUNTRIES:
                    p.nationality = None
                    cleared_bogus += 1
                if p.nationality is None:
                    # Unknown nationality -> do not falsely trigger overseas cap violation
                    p.is_indian = False
                    p.is_overseas = False

            if p.is_overseas != old_os or p.is_indian != old_ind:
                fixed_os += 1

        db.commit()
        print(f"Metadata repair done: fixed_nat={fixed_nat}, cleared_bogus_franchise_nats={cleared_bogus}, fixed_indian_overseas_flags={fixed_os}")

        # Print spot-check on key players
        for nm in ("A Mhatre", "WG Jacks", "D Brevis", "GD Phillips", "PD Salt", "N Pooran", "DA Miller", "M Pathirana", "Noor Ahmad", "MP Stoinis", "S Dube", "MS Dhoni", "Rashid Khan", "SP Narine", "AB de Villiers"):
            row = db.query(Player).filter(Player.official_name == nm).order_by(Player.total_t20_matches.desc()).first()
            if row:
                print(f"  {row.official_name:18s} | nat={str(row.nationality):14s} | ind={str(row.is_indian):5s} | os={str(row.is_overseas):5s} | role={row.primary_role}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
