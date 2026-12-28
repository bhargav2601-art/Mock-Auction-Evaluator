import re
from typing import Any, Optional

from rapidfuzz import fuzz, process
from sqlalchemy.orm import Session

from app.models import Player, PlayerAlias
from app.services.identity_resolver import normalize_name

# Unicode cleanup regex (WhatsApp LRM/RLM/BOM/ZWSP/narrow no-break space)
_INVISIBLE_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff\u200b-\u200d\u00a0\u202f]")

# Common WhatsApp message header patterns:
#   [28/12/26, 10:15:22 AM] Darshan: ...
#   28/12/2026, 22:14 - Akash: ...
#   12/28/26, 9:05 pm - Bhargav: ...
_WA_HEADER_RE = re.compile(
    r"^\s*(?:\[?\d{1,4}[\/\-.]\d{1,2}[\/\-.]\d{1,4}[,\s]+\d{1,2}:\d{2}(?::\d{2})?\s*(?:[AaPp][Mm])?\]?\s*[-–—]?\s*)([^:]{1,40}):\s*(.*)$"
)
# Also handle bare "10:15 pm - Sender:"
_WA_TIME_ONLY_RE = re.compile(
    r"^\s*\d{1,2}:\d{2}(?::\d{2})?\s*(?:[AaPp][Mm])?\s*[-–—]\s*([^:]{1,40}):\s*(.*)$"
)

# Team header patterns inside messages
_TEAM_HEADER_RE = re.compile(
    r"^\s*(?:[*_~=•\-🎯🏏🔵🟡🔴🟣🟠🔷🩷]+\s*)?"
    r"(?:(?:team|squad|franchise|xi|owner|draft)\s*[:\-–—]?\s*)?"
    r"([A-Za-z][A-Za-z0-9\s'&().\-]{1,45}?)"
    r"(?:\s*(?:'s\s+(?:team|squad|xi|playing\s+xi)|team|squad|playing\s+xi|xi|final\s+xi))?"
    r"\s*(?:[*_~=]+)?\s*[:\-–—]?\s*$",
    re.IGNORECASE,
)

_IMPACT_SECTION_RE = re.compile(
    r"\b(impact\s*(?:players?|subs?|options?|list)?|imp\s*(?:players?|subs?|options?)?|substitutes?|subs?)\b",
    re.IGNORECASE,
)
_BATTING_IMPACT_RE = re.compile(r"\b(bat(?:ting)?\s*(?:imp(?:act)?|sub)|imp(?:act)?\s*[\(\[]?\s*bat)\b", re.IGNORECASE)
_BOWLING_IMPACT_RE = re.compile(r"\b(bowl(?:ing)?\s*(?:imp(?:act)?|sub)|imp(?:act)?\s*[\(\[]?\s*bowl)\b", re.IGNORECASE)

_CAPTAIN_RE = re.compile(r"(?:\(\s*c\s*\)|\[\s*c\s*\]|\bcap(?:tain)?\b|©|\*c\*)", re.IGNORECASE)
_WK_RE = re.compile(r"(?:\(\s*wk\s*\)|\[\s*wk\s*\]|\(\s*w\/k\s*\)|\bwicket\s*keeper\b|\bwk\b|🧤)", re.IGNORECASE)
_OVERSEAS_RE = re.compile(r"(?:\(\s*(?:os|f|overseas|foreign)\s*\)|\[\s*(?:os|f)\s*\]|✈️)", re.IGNORECASE)
_NUMBERED_PREFIX_RE = re.compile(r"^\s*(?:\d{1,2}\s*[.)\]:\-]\s*|[•\-*▪▸➤→✅🔹🔸]\s*)")

# Well-known chat filler lines to ignore safely
_NOISE_WORDS = {
    "ok", "okay", "done", "sent", "nice", "good", "great", "bro", "bros", "guys",
    "wait", "updated", "final", "confirmed", "lock", "locked", "thanks", "thank you",
    "hi", "hello", "hey", "yes", "no", "cool", "lol", "haha", "wow", "team", "squad",
    "playing xi", "playing 11", "xi", "starting xi", "bench", "backups", "backup",
    "this message was deleted", "you deleted this message", "<media omitted>",
}

# Common OCR/typing/WhatsApp spelling substitutions in Indian cricket chats
_TYPO_MAP = [
    (r"\bjyer\b", "iyer"),
    (r"\bsharam\b", "sharma"),
    (r"\bshram\b", "sharma"),
    (r"\bwashigton\b", "washington"),
    (r"\bwashington\b", "washington"),
    (r"\bphilips\b", "phillips"),
    (r"\bromarjo\b", "romario"),
    (r"\bsheperd\b", "shepherd"),
    (r"\bbumra\b", "bumrah"),
    (r"\bpandaya\b", "pandya"),
    (r"\bjadejaa\b", "jadeja"),
    (r"\bkholi\b", "kohli"),
    (r"\bsuryakmar\b", "suryakumar"),
    (r"\bsky\b", "suryakumar yadav"),
    (r"\bhitman\b", "rohit sharma"),
    (r"\bmsd\b", "ms dhoni"),
    (r"\bkl\b", "kl rahul"),
    (r"\bjaiswaal\b", "jaiswal"),
    (r"\bbhuvi\b", "bhuvneshwar kumar"),
    (r"\bnatrazan\b", "natarajan"),
    (r"\bchahal\b", "yuzvendra chahal"),
    (r"\baxer\b", "axar"),
    (r"\bashwin\b", "ravichandran ashwin"),
    (r"\bkuldeep\b", "kuldeep yadav"),
    (r"\bklass?en\b", "heinrich klaasen"),
    (r"\bstoinis\b", "marcus stoinis"),
    (r"\bpo?oran\b", "nicholas pooran"),
    (r"\bhe[tt]myer\b", "shimron hetmyer"),
    (r"\bbuttler\b", "jos buttler"),
    (r"\bbutler\b", "jos buttler"),
    (r"\bhazelwood\b", "hazlewood"),
    (r"\bstark\b", "mitchell starc"),
    (r"\bcumins\b", "cummins"),
    (r"\bbrevis\b", "dewald brevis"),
    (r"\bpathirana\b", "matheesha pathirana"),
    (r"\bchakravarthy\b", "varun chakravarthy"),
    (r"\bchakravarty\b", "varun chakravarthy"),
]

# High-signal single-token surname/given-name shortcuts used in real WhatsApp auctions
# Always marked as `ambiguous` (subject to user confirmation!) unless there's an exact single match
_KNOWN_SINGLE_TOKEN_HINTS = {
    "siraj": "Mohammed Siraj",
    "washington": "Washington Sundar",
    "washigton": "Washington Sundar",
    "sundar": "Washington Sundar",
    "bumrah": "Jasprit Bumrah",
    "hardik": "Hardik Pandya",
    "kohli": "Virat Kohli",
    "rohit": "Rohit Sharma",
    "gill": "Shubman Gill",
    "iyer": "Shreyas Iyer",
    "pant": "Rishabh Pant",
    "samson": "Sanju Samson",
    "jaiswal": "Yashasvi Jaiswal",
    "abhishek": "Abhishek Sharma",
    "tilak": "Tilak Varma",
    "rinku": "Rinku Singh",
    "dube": "Shivam Dube",
    "jadeja": "Ravindra Jadeja",
    "axar": "Axar Patel",
    "arshdeep": "Arshdeep Singh",
    "shami": "Mohammed Shami",
    "rashid": "Rashid Khan",
    "narine": "Sunil Narine",
    "russell": "Andre Russell",
    "boult": "Trent Boult",
    "rabada": "Kagiso Rabada",
    "varun": "Varun Chakravarthy",
    "bishnoi": "Ravi Bishnoi",
    "ishankishan": "Ishan Kishan",
    "jitesh": "Jitesh Sharma",
    "dhruv": "Dhruv Jurel",
    "noor": "Noor Ahmad",
    "stubbs": "Tristan Stubbs",
    "head": "Travis Head",
    "salt": "Phil Salt",
    "marsh": "Mitchell Marsh",
    "inglis": "Josh Inglis",
    "green": "Cameron Green",
    "livingstone": "Liam Livingstone",
    "maxwell": "Glenn Maxwell",
    "miller": "David Miller",
    "archer": "Jofra Archer",
    "wood": "Mark Wood",
    "ferguson": "Lockie Ferguson",
    "coetzee": "Gerald Coetzee",
    "patidar": "Rajat Patidar",
    "gaikwad": "Ruturaj Gaikwad",
    "parag": "Riyan Parag",
    "sudharsan": "Sai Sudharsan",
    "shashank": "Shashank Singh",
    "prabhsimran": "Prabhsimran Singh",
    "ramandeep": "Ramandeep Singh",
    "harsh": "Harshit Rana",
    "mayank": "Mayank Yadav",
    "avesh": "Avesh Khan",
    "mukesh": "Mukesh Kumar",
    "khaleel": "Khaleel Ahmed",
    "tushar": "Tushar Deshpande",
    "prasi": "Prasidh Krishna",
    "prasidh": "Prasidh Krishna",
}

# Verified Cricsheet full-name -> Cricsheet registered short-initial crosswalk
# (Cricsheet people.csv stores many IPL/T20I stars under initials like "JJ Bumrah" / "RG Sharma")
_FULL_TO_CRICSHEET_ALIASES = {
    "rohit sharma": "RG Sharma",
    "virat kohli": "V Kohli",
    "jasprit bumrah": "JJ Bumrah",
    "suryakumar yadav": "SA Yadav",
    "hardik pandya": "HH Pandya",
    "shreyas iyer": "SS Iyer",
    "yashasvi jaiswal": "YBK Jaiswal",
    "rishabh pant": "RR Pant",
    "axar patel": "AR Patel",
    "mitchell starc": "MA Starc",
    "shivam dube": "S Dube",
    "yuzvendra chahal": "YS Chahal",
    "phil salt": "PD Salt",
    "rajat patidar": "RM Patidar",
    "glenn phillips": "GD Phillips",
    "rinku singh": "RK Singh",
    "ravindra jadeja": "RA Jadeja",
    "trent boult": "TA Boult",
    "varun chakravarthy": "CV Varun",
    "sai sudharsan": "B Sai Sudharsan",
    "travis head": "TM Head",
    "heinrich klaasen": "H Klaasen",
    "nitish kumar reddy": "Nithish Kumar Reddy",
    "romario shepherd": "R Shepherd",
    "andre russell": "AD Russell",
    "pat cummins": "PJ Cummins",
    "bhuvneshwar kumar": "B Kumar",
    "sanju samson": "SV Samson",
    "jos buttler": "JC Buttler",
    "riyan parag": "R Parag",
    "shimron hetmyer": "SO Hetmyer",
    "sunil narine": "SP Narine",
    "kagiso rabada": "K Rabada",
    "josh hazlewood": "JR Hazlewood",
    "ruturaj gaikwad": "RD Gaikwad",
    "prabhsimran singh": "P Simran Singh",
    "dewald brevis": "D Brevis",
    "jitesh sharma": "JM Sharma",
    "nicholas pooran": "N Pooran",
    "david miller": "DA Miller",
    "marcus stoinis": "MP Stoinis",
    "matheesha pathirana": "M Pathirana",
    "khaleel ahmed": "KK Ahmed",
    "tushar deshpande": "TU Deshpande",
    "ms dhoni": "MS Dhoni",
    "ravichandran ashwin": "R Ashwin",
    "krunal pandya": "KH Pandya",
    "ishan kishan": "Ishan Kishan",
    "rahul tewatia": "R Tewatia",
    "shardul thakur": "SN Thakur",
    "deepak chahar": "DL Chahar",
    "kyle jamieson": "KA Jamieson",
    "sam curran": "SM Curran",
    "liam livingstone": "LS Livingstone",
    "glenn maxwell": "GJ Maxwell",
    "will jacks": "WG Jacks",
    "ryan rickelton": "RD Rickelton",
    "quinton de kock": "Q de Kock",
    "sherfane rutherford": "SE Rutherford",
    "mitchell santner": "MJ Santner",
    "devon conway": "DP Conway",
    "rachin ravindra": "R Ravindra",
    "moeen ali": "MM Ali",
    "ben stokes": "BA Stokes",
    "jofra archer": "JC Archer",
    "mark wood": "MA Wood",
    "lockie ferguson": "LH Ferguson",
    "marco jansen": "M Jansen",
    "aiden markram": "AK Markram",
    "tristan stubbs": "T Stubbs",
    "jake fraser mcgurk": "J Fraser-McGurk",
    "mitchell marsh": "MR Marsh",
    "cameron green": "C Green",
    "josh inglis": "JP Inglis",
    "wanindu hasaranga": "PWH de Silva",
    "maheesh theekshana": "M Theekshana",
    "fazalhaq farooqi": "Fazalhaq Farooqi",
    "alzarri joseph": "AS Joseph",
    "shamar joseph": "S Joseph",
    "tim david": "TH David",
    "kieron pollard": "KA Pollard",
    "dwayne bravo": "DJ Bravo",
    "rohit": "RG Sharma",
    "virat": "V Kohli",
    "shreyas": "SS Iyer",
    "suryakumar": "SA Yadav",
    "rishabh": "RR Pant",
    "hardik": "HH Pandya",
    "sanju": "SV Samson",
    "ruturaj": "RD Gaikwad",
    "jitesh": "JM Sharma",
    "rinku": "RK Singh",
    "khaleel": "KK Ahmed",
    "mohammed siraj": "Mohammed Siraj",
    "mohammed shami": "Mohammed Shami",
    "t natarajan": "T Natarajan",
    "harshal patel": "HV Patel",
    "umesh yadav": "UT Yadav",
    "ajinkya rahane": "AM Rahane",
    "dinesh karthik": "KD Karthik",
    "wriddhiman saha": "WP Saha",
    "mayank agarwal": "MA Agarwal",
    "manish pandey": "MK Pandey",
    "deepak hooda": "DJ Hooda",
    "rahul tripathi": "RA Tripathi",
    "venkatesh iyer": "VR Iyer",
    "abdul samad": "Abdul Samad",
    "shahrukh khan": "M Shahrukh Khan",
    "devdutt padikkal": "D Padikkal",
    "naman dhir": "Naman Dhir",
    "ashutosh sharma": "Ashutosh Sharma",
    "abhishek porel": "Abishek Porel",
    "sameer rizvi": "Sameer Rizvi",
    "nehal wadhera": "Nehal Wadhera",
    "raghuvanshi": "A Raghuvanshi",
    "angkrish raghuvanshi": "A Raghuvanshi",
    "rasikh salam": "Rasikh Salam",
    "yash dayal": "Yash Dayal",
    "vaibhav arora": "VG Arora",
    "suyash sharma": "Suyash Sharma",
}


def _clean_text(raw: str) -> str:
    txt = _INVISIBLE_RE.sub(" ", raw or "")
    txt = txt.replace("\r\n", "\n").replace("\r", "\n")
    return txt


def _normalize_with_typos(name: str) -> str:
    s = normalize_name(name)
    # Transposition/typo normalization
    for pat, repl in _TYPO_MAP:
        s = re.sub(pat, repl, s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _strip_role_tokens(line: str) -> tuple[str, dict[str, Any]]:
    is_cap = bool(_CAPTAIN_RE.search(line))
    is_wk = bool(_WK_RE.search(line))
    is_os = bool(_OVERSEAS_RE.search(line))
    impact_role: Optional[str] = None
    if _BATTING_IMPACT_RE.search(line) or re.search(r"\(\s*bat(?:ting)?\s*\)", line, re.IGNORECASE):
        impact_role = "batting"
    elif _BOWLING_IMPACT_RE.search(line) or re.search(r"\(\s*bowl(?:ing)?\s*\)", line, re.IGNORECASE):
        impact_role = "bowling"
    elif re.search(r"\(\s*imp(?:act)?\s*\)|\[\s*imp(?:act)?\s*\]|\bimp(?:act)?\s*(?:player|sub)\b", line, re.IGNORECASE):
        impact_role = "general"

    cleaned = line
    cleaned = _NUMBERED_PREFIX_RE.sub("", cleaned)
    cleaned = _BATTING_IMPACT_RE.sub("", cleaned)
    cleaned = _BOWLING_IMPACT_RE.sub("", cleaned)
    cleaned = re.sub(r"\(\s*(?:c|wk|w/k|os|f|imp|impact|cap|captain|bat|bowl|ar|allrounder|all-rounder|bat impact|bowl impact|overseas|foreign|ip|sub|vc|vice captain)(?:\s*[,/&+]\s*(?:c|wk|os|f|imp|impact|cap|bat|bowl|ip|sub|vc))*\s*\)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\[\s*(?:c|wk|w/k|os|f|imp|impact|cap|bat|bowl|ip|sub|vc)\s*\]", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:captain|cap|wk|w/k|wicketkeeper|keeper|impact\s*player|impact\s*sub|impact|ip|vc|overseas|all[- ]?rounder|batter|batsman|bowler|spinner|pacer|finisher|opener)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[©🧤✈️*`~_]", " ", cleaned)
    # Strip trailing prices like "- 14 Cr", "18cr", "₹12.5"
    cleaned = re.sub(r"[-–—,:]?\s*₹?\s*\d+(?:\.\d+)?\s*(?:cr(?:ore)?s?|lakh?s?|l)?\s*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*[-–—|/,:()]+\s*$", "", cleaned)
    cleaned = re.sub(r"^\s*[-–—|/,:()]+\s*", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    return cleaned, {
        "is_captain": is_cap,
        "is_wicketkeeper": is_wk,
        "is_overseas_hint": is_os,
        "impact_role": impact_role,
    }


def _looks_like_team_header(line: str, is_new_sender_first_line: bool) -> Optional[str]:
    low = _INVISIBLE_RE.sub(" ", line).strip()
    if not low or _IMPACT_SECTION_RE.search(low):
        return None
    # Strip markdown formatting
    stripped = re.sub(r"[*_~=•🎯🏏🔵🟡🔴🟣🟠🔷🩷]", "", low).strip()
    if not stripped:
        return None
    if re.match(r"^\d{1,2}\s*[.)\]:\-]\s+[A-Za-z]", low):
        return None  # numbered player!
    if stripped.lower() in _NOISE_WORDS:
        return None

    # Strong explicit team header indicators
    explicit = bool(
        re.search(r"\b(?:team|squad|playing\s*xi|playing\s*11|final\s*xi|starting\s*xi|xi|owner|franchise)\b", stripped, re.IGNORECASE)
        or re.search(r"'s\s+", stripped, re.IGNORECASE)
        or (low.startswith("*") and low.endswith("*") and len(stripped) <= 36)
        or (low.endswith(":") and len(stripped.split()) <= 5)
    )
    if explicit:
        cleaned = re.sub(r"[:\-–—]+$", "", stripped).strip()
        if 2 <= len(cleaned) <= 48 and not _CAPTAIN_RE.search(low) and not _WK_RE.search(low):
            return cleaned

    if is_new_sender_first_line and len(stripped.split()) <= 3 and len(stripped) <= 28:
        # Check if it's purely a short team label (no C/WK tags)
        if not _CAPTAIN_RE.search(low) and not _WK_RE.search(low) and not re.search(r"\b(?:c|wk)\b", stripped, re.IGNORECASE):
            return None
    return None


def _is_noise_line(line: str) -> bool:
    cleaned = re.sub(r"[^a-z0-9\s<>]", " ", line.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned or len(cleaned) < 2:
        return True
    if cleaned in _NOISE_WORDS:
        return True
    if any(p in cleaned for p in ("messages and calls are end to end encrypted", "created group", "added you", "changed the subject", "media omitted")):
        return True
    return False


class PlayerFuzzyIndex:
    """Fast reusable fuzzy matcher built over verified DB players and aliases."""

    def __init__(self, db: Session):
        self.players: list[Player] = db.query(Player).all()
        self.by_id: dict[int, Player] = {p.id: p for p in self.players}
        self.exact_map: dict[str, list[Player]] = {}
        self.choice_strings: dict[str, int] = {}  # normalized string -> player_id (best IPL/T20 if dup)
        self.all_choices: list[tuple[str, int, str]] = []  # (norm_name, pid, label)

        # Sort so active/experienced IPL players win duplicate choice string slots first
        ordered = sorted(
            self.players,
            key=lambda p: (
                1 if p.is_active_recent else 0,
                p.total_ipl_matches,
                p.total_t20_matches,
            ),
            reverse=True,
        )
        for p in ordered:
            for nm in (p.official_name, p.unique_name):
                nrm = normalize_name(nm)
                if nrm:
                    self.exact_map.setdefault(nrm, [])
                    if not any(x.id == p.id for x in self.exact_map[nrm]):
                        self.exact_map[nrm].append(p)
                    if nrm not in self.choice_strings:
                        self.choice_strings[nrm] = p.id
            self.all_choices.append((normalize_name(p.official_name), p.id, p.official_name))

        # Include verified aliases (e.g. abbreviated initials from Cricsheet match sheets)
        aliases = db.query(PlayerAlias.player_id, PlayerAlias.normalized_alias).all()
        for pid, nrm in aliases:
            if not nrm or pid not in self.by_id:
                continue
            p = self.by_id[pid]
            self.exact_map.setdefault(nrm, [])
            if not any(x.id == pid for x in self.exact_map[nrm]):
                self.exact_map[nrm].append(p)
            if nrm not in self.choice_strings:
                self.choice_strings[nrm] = pid

        self._choice_keys = list(self.choice_strings.keys())
        # Precompute surname lookup for cricket initials & single-token queries
        self.by_surname: dict[str, list[Player]] = {}
        self.by_first_initial_surname: dict[tuple[str, str], list[Player]] = {}
        for p in ordered:
            parts = normalize_name(p.official_name).split()
            if parts:
                sur = parts[-1]
                self.by_surname.setdefault(sur, []).append(p)
                if len(parts) >= 2:
                    self.by_first_initial_surname.setdefault((parts[0][0], sur), []).append(p)

    def _serialize_cand(self, p: Player, score: float) -> dict[str, Any]:
        return {
            "id": p.id,
            "official_name": p.official_name,
            "unique_name": p.unique_name,
            "primary_role": p.primary_role,
            "nationality": p.nationality,
            "is_overseas": p.is_overseas,
            "is_wicketkeeper": p.is_wicketkeeper,
            "is_active_recent": p.is_active_recent,
            "total_t20_matches": p.total_t20_matches,
            "total_ipl_matches": p.total_ipl_matches,
            "overall_rating": round(p.overall_rating, 2) if p.overall_rating is not None else None,
            "data_confidence": p.data_confidence,
            "match_score": round(float(score), 1),
        }

    def resolve(self, raw_name: str) -> dict[str, Any]:
        nrm_raw = normalize_name(raw_name)
        nrm_fix = _normalize_with_typos(raw_name)
        tokens = nrm_fix.split()

        if not nrm_raw:
            return {"status": "unrecognized", "matched_player": None, "candidates": [], "confidence": 0.0, "corrected_from": None}

        # 1. Single-token shortcut (e.g., "SIRAJ", "WASHIGTON") — ALWAYS flag ambiguous for user verification!
        is_single_token = len(nrm_raw.split()) == 1
        if is_single_token:
            hint_full = _KNOWN_SINGLE_TOKEN_HINTS.get(nrm_raw) or _KNOWN_SINGLE_TOKEN_HINTS.get(nrm_fix)
            cands: list[Player] = []
            if hint_full:
                hn = normalize_name(hint_full)
                cands.extend(self.exact_map.get(hn, []))
            for p in self.by_surname.get(nrm_fix, []):
                if p.id not in {x.id for x in cands}:
                    cands.append(p)
            for p in self.by_surname.get(nrm_raw, []):
                if p.id not in {x.id for x in cands}:
                    cands.append(p)
            # Also look for exact first-name matches
            if not cands:
                for p in self.players:
                    ps = normalize_name(p.official_name).split()
                    if ps and (ps[0] == nrm_fix or ps[0] == nrm_raw):
                        cands.append(p)
                        if len(cands) >= 6:
                            break
            if not cands:
                hits = process.extract(nrm_fix, self._choice_keys, scorer=fuzz.WRatio, limit=5)
                for key, sc, _ in hits:
                    if sc >= 72:
                        p = self.by_id[self.choice_strings[key]]
                        if p.id not in {x.id for x in cands}:
                            cands.append(p)
            cands_sorted = sorted(
                cands,
                key=lambda p: (
                    1 if (hint_full and normalize_name(p.official_name) == normalize_name(hint_full)) else 0,
                    1 if p.is_active_recent else 0,
                    p.total_ipl_matches,
                    p.total_t20_matches,
                ),
                reverse=True,
            )[:6]
            if cands_sorted:
                return {
                    "status": "ambiguous",
                    "matched_player": None,
                    "suggested_player_id": cands_sorted[0].id,
                    "candidates": [self._serialize_cand(p, 92.0 if i == 0 and hint_full else 78.0 - i * 4) for i, p in enumerate(cands_sorted)],
                    "confidence": 75.0,
                    "corrected_from": raw_name,
                    "reason": f"Abbreviated single-word name '{raw_name}' requires identity confirmation.",
                }

        # 1b. Canonical full-name -> Cricsheet initial crosswalk (auto-resolves e.g. "SHREYAS JYER" -> "SS Iyer")
        mapped_short = _FULL_TO_CRICSHEET_ALIASES.get(nrm_fix) or _FULL_TO_CRICSHEET_ALIASES.get(nrm_raw)
        if mapped_short:
            mn = normalize_name(mapped_short)
            hits = self.exact_map.get(mn, [])
            if hits:
                # Pick highest IPL/active match if duplicate name in DB
                best = sorted(hits, key=lambda p: (1 if p.is_active_recent else 0, p.total_ipl_matches, p.total_t20_matches), reverse=True)[0]
                was_typo = (nrm_fix != nrm_raw)
                return {
                    "status": "auto_corrected" if (was_typo or normalize_name(best.official_name) != nrm_raw) else "matched",
                    "matched_player": self._serialize_cand(best, 98.0 if was_typo else 99.5),
                    "candidates": [self._serialize_cand(p, 98.0 if i == 0 else 70.0) for i, p in enumerate(hits[:5])],
                    "confidence": 98.0 if was_typo else 99.5,
                    "corrected_from": raw_name if was_typo else None,
                    "reason": f"Resolved '{raw_name}' → '{best.official_name}' (verified Cricsheet identity)",
                }

        # 2. Exact match on official/unique/alias (original OR typo-corrected)
        for cand_key, was_corrected in ((nrm_raw, False), (nrm_fix, nrm_fix != nrm_raw)):
            hits = self.exact_map.get(cand_key, [])
            if len(hits) == 1:
                p = hits[0]
                return {
                    "status": "auto_corrected" if was_corrected else "matched",
                    "matched_player": self._serialize_cand(p, 97.0 if was_corrected else 100.0),
                    "candidates": [self._serialize_cand(p, 97.0 if was_corrected else 100.0)],
                    "confidence": 97.0 if was_corrected else 100.0,
                    "corrected_from": raw_name if was_corrected else None,
                    "reason": f"Normalized spelling '{raw_name}' → '{p.official_name}'" if was_corrected else None,
                }
            if len(hits) > 1:
                ranked = sorted(hits, key=lambda p: (p.is_active_recent, p.total_ipl_matches, p.total_t20_matches), reverse=True)
                return {
                    "status": "ambiguous",
                    "matched_player": None,
                    "suggested_player_id": ranked[0].id,
                    "candidates": [self._serialize_cand(p, 95.0) for p in ranked[:6]],
                    "confidence": 85.0,
                    "corrected_from": raw_name,
                    "reason": f"Multiple players share name '{raw_name}'. Please confirm exact identity.",
                }

        # 3. Initial + Surname matching (e.g. "V Kohli", "S Iyer", "J Bumrah", "R Sharma")
        if len(tokens) == 2 and len(tokens[0]) <= 2:
            init = tokens[0][0]
            sur = tokens[1]
            cands = self.by_first_initial_surname.get((init, sur), [])
            # Rank by recent IPL relevance
            cands = sorted(cands, key=lambda p: (p.is_active_recent, p.total_ipl_matches, p.total_t20_matches), reverse=True)
            if len(cands) == 1:
                p = cands[0]
                return {
                    "status": "auto_corrected",
                    "matched_player": self._serialize_cand(p, 96.0),
                    "candidates": [self._serialize_cand(p, 96.0)],
                    "confidence": 96.0,
                    "corrected_from": raw_name,
                    "reason": f"Matched initial '{raw_name}' → '{p.official_name}'",
                }
            if len(cands) > 1:
                top_ipl = cands[0].total_ipl_matches
                second_ipl = cands[1].total_ipl_matches
                # If clearly dominated by one active IPL star (e.g., V Kohli 282 vs minor 0) auto-resolve with correction flag
                if top_ipl >= 25 and second_ipl <= 5 and cands[0].is_active_recent:
                    p = cands[0]
                    return {
                        "status": "auto_corrected",
                        "matched_player": self._serialize_cand(p, 95.0),
                        "candidates": [self._serialize_cand(x, 95.0 if i == 0 else 65.0) for i, x in enumerate(cands[:5])],
                        "confidence": 95.0,
                        "corrected_from": raw_name,
                        "reason": f"Matched '{raw_name}' → '{p.official_name}' (verify if different player intended).",
                    }
                return {
                    "status": "ambiguous",
                    "matched_player": None,
                    "suggested_player_id": cands[0].id,
                    "candidates": [self._serialize_cand(p, 88.0 - i * 4) for i, p in enumerate(cands[:6])],
                    "confidence": 80.0,
                    "corrected_from": raw_name,
                    "reason": f"Multiple players match '{raw_name}'. Please confirm.",
                }

        # 4. General fuzzy search (handles SHREYAS JYER, ROMARJO SHEPHERD, GLENN PHILIPS, JITESH SHARAM, etc.)
        hits = process.extract(nrm_fix, self._choice_keys, scorer=fuzz.WRatio, limit=12)
        seen_pids: set[int] = set()
        scored_cands: list[tuple[float, Player]] = []
        for key, sc, _ in hits:
            pid = self.choice_strings[key]
            if pid in seen_pids:
                continue
            seen_pids.add(pid)
            p = self.by_id[pid]
            # Extra check against official_name directly so aliases like "S Iyer" don't confuse full-name scores
            sc_off = max(fuzz.WRatio(nrm_fix, normalize_name(p.official_name)), fuzz.token_set_ratio(nrm_fix, normalize_name(p.official_name)))
            best_sc = max(float(sc), float(sc_off))
            if best_sc >= 68.0:
                scored_cands.append((best_sc, p))

        # Also boost candidates matching surname token with high similarity (e.g. "shreyas jyer" vs "s iyer")
        if len(tokens) >= 2:
            sur_tok = tokens[-1]
            first_init = tokens[0][0]
            for sur_key, plist in self.by_surname.items():
                if fuzz.ratio(sur_tok, sur_key) >= 75:
                    for p in plist[:4]:
                        if p.id in seen_pids:
                            continue
                        p_first = normalize_name(p.official_name).split()[0]
                        if p_first and p_first[0] == first_init:
                            # Combine surname similarity + initial/first name bonus
                            comb_sc = 0.55 * fuzz.ratio(sur_tok, sur_key) + 0.45 * max(fuzz.ratio(tokens[0], p_first), 88.0 if len(p_first) == 1 else 60.0)
                            if comb_sc >= 74.0:
                                seen_pids.add(p.id)
                                scored_cands.append((comb_sc, p))

        # Sort by match score, prioritizing matching first initial & active IPL stars
        def _rank_cand(item: tuple[float, Player]):
            sc, p = item
            pf = normalize_name(p.official_name).split()
            init_match = 1 if (tokens and pf and pf[0][0] == tokens[0][0]) else 0
            return (init_match, round(sc / 4.0) * 4.0, 1 if p.is_active_recent else 0, p.total_ipl_matches, p.total_t20_matches)

        scored_cands.sort(key=_rank_cand, reverse=True)
        top_cands = scored_cands[:6]

        if not top_cands:
            return {"status": "unrecognized", "matched_player": None, "candidates": [], "confidence": 0.0, "corrected_from": raw_name, "reason": f"No verified player found matching '{raw_name}'."}

        top_sc, top_p = top_cands[0]
        second_sc = top_cands[1][0] if len(top_cands) > 1 else 0.0

        # Auto-resolve high-confidence fuzzy typos (e.g. ROMARJO SHEPHERD -> R Shepherd, GLENN PHILIPS -> GD Phillips)
        if top_sc >= 87.0 and (top_sc - second_sc >= 5.0 or (top_p.is_active_recent and top_p.total_ipl_matches >= 10)):
            return {
                "status": "auto_corrected",
                "matched_player": self._serialize_cand(top_p, top_sc),
                "candidates": [self._serialize_cand(p, s) for s, p in top_cands],
                "confidence": round(top_sc, 1),
                "corrected_from": raw_name,
                "reason": f"Auto-corrected typo '{raw_name}' → '{top_p.official_name}' ({top_sc:.0f}% match)",
            }

        return {
            "status": "ambiguous",
            "matched_player": None,
            "suggested_player_id": top_p.id,
            "candidates": [self._serialize_cand(p, s) for s, p in top_cands],
            "confidence": round(top_sc, 1),
            "corrected_from": raw_name,
            "reason": f"Closest match to '{raw_name}' requires confirmation ({top_sc:.0f}% match).",
        }


def parse_whatsapp_chat(db: Session, raw_chat: str) -> dict[str, Any]:
    """
    Parse ANY messy WhatsApp group conversation containing 1 or more mock-auction squads.
    Supports timestamps, multiple teams in a single message, numbered/unnumbered lists,
    inconsistent caps, typos, abbreviations, Unicode, (C)/(WK)/(OS), and multiple
    batting/bowling Impact Player options.
    """
    text = _clean_text(raw_chat)
    lines = text.split("\n")
    matcher = PlayerFuzzyIndex(db)

    teams_raw: list[dict[str, Any]] = []
    cur_team: Optional[dict[str, Any]] = None
    cur_sender: Optional[str] = None
    in_impact_mode: Optional[str] = None  # None | 'general' | 'batting' | 'bowling'

    def _start_team(owner: str, team_name: Optional[str] = None) -> dict[str, Any]:
        nonlocal in_impact_mode
        in_impact_mode = None
        clean_owner = re.sub(r"[*_~]+", "", owner or "Participant").strip() or "Participant"
        tname = (team_name or f"{clean_owner}'s XI").strip()
        # Generate short code
        words = re.findall(r"[A-Za-z0-9]+", tname)
        if len(words) >= 2:
            code = (words[0][:2] + words[1][:2]).upper()
        elif words:
            code = words[0][:4].upper()
        else:
            code = f"TM{len(teams_raw) + 1}"
        # Guarantee unique code
        used = {t["short_code"] for t in teams_raw}
        base_code = code
        k = 2
        while code in used:
            code = f"{base_code[:3]}{k}"
            k += 1
        t = {
            "owner_name": clean_owner,
            "team_name": tname,
            "short_code": code,
            "raw_entries": [],
        }
        teams_raw.append(t)
        return t

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        # Detect WhatsApp message prefix [date, time] Sender: body
        sender_changed = False
        body = line
        m = _WA_HEADER_RE.match(line) or _WA_TIME_ONLY_RE.match(line)
        if m:
            new_sender = m.group(1).strip()
            body = m.group(2).strip()
            # Filter out false positives like "Impact Player: X" or "Playing XI: X"
            s_low = new_sender.lower()
            if not any(k in s_low for k in ("impact", "playing", "captain", "keeper", "bench", "sub", "team", "squad", "bat", "bowl")):
                if new_sender != cur_sender:
                    cur_sender = new_sender
                    sender_changed = True
                if not body:
                    continue
                # If sender started a new message and the current team has >= 5 players already, prepare to split
                if sender_changed and cur_team and len(cur_team["raw_entries"]) >= 5:
                    cur_team = None
                    in_impact_mode = None
            else:
                body = line

        if _is_noise_line(body):
            continue

        # Check Impact section header line (e.g. "Impact Players:", "Batting Impact: X", "Imp Sub - Y")
        if _IMPACT_SECTION_RE.search(body):
            sec_role = "general"
            if _BATTING_IMPACT_RE.search(body):
                sec_role = "batting"
            elif _BOWLING_IMPACT_RE.search(body):
                sec_role = "bowling"
            # Check if players follow inline after ":" or "-"
            inline_m = re.split(r"[:\-–—]", body, maxsplit=1)
            in_impact_mode = sec_role
            if len(inline_m) == 2 and inline_m[1].strip():
                tail = inline_m[1].strip()
                # Split comma / slash / & separated impact players inline!
                for part in re.split(r"[,/&|;]+|\band\b", tail, flags=re.IGNORECASE):
                    part = part.strip()
                    if not part or _is_noise_line(part):
                        continue
                    if cur_team is None:
                        cur_team = _start_team(cur_sender or "Team 1")
                    p_name, flags = _strip_role_tokens(part)
                    if p_name and len(p_name) >= 2:
                        cur_team["raw_entries"].append({
                            "raw_line": part,
                            "clean_name": p_name,
                            "is_impact": True,
                            "impact_role": flags["impact_role"] or sec_role,
                            "is_captain": flags["is_captain"],
                            "is_wicketkeeper": flags["is_wicketkeeper"],
                            "is_overseas_hint": flags["is_overseas_hint"],
                        })
            continue

        # Check team header (allows multiple teams in one single WhatsApp message!)
        hdr = _looks_like_team_header(body, sender_changed)
        if hdr:
            # Avoid splitting if the header is just "Playing XI" under an already-empty team
            hdr_low = hdr.lower()
            if hdr_low in ("playing xi", "playing 11", "final xi", "starting xi", "xi") and cur_team and len(cur_team["raw_entries"]) == 0:
                in_impact_mode = None
                continue
            if re.search(r"\b(?:playing\s*xi|playing\s*11|starting\s*xi)\b", hdr_low) and cur_team and len(cur_team["raw_entries"]) == 0:
                in_impact_mode = None
                continue
            # Guess owner name from header if not provided by sender
            owner_guess = re.sub(r"(?:'s\s+)?(?:team|squad|playing\s*xi|final\s*xi|xi)$", "", hdr, flags=re.IGNORECASE).strip()
            owner_guess = re.sub(r"^(?:team|squad)\s+", "", owner_guess, flags=re.IGNORECASE).strip()
            # If sender exists & matches or is empty, prefer cleaner owner
            owner_final = owner_guess if owner_guess else (cur_sender or f"Participant {len(teams_raw) + 1}")
            cur_team = _start_team(owner_final, hdr)
            continue

        # Check comma-separated single-line player list (e.g., "1. Rohit, 2. Gill, ...")
        sub_parts = [body]
        if body.count(",") >= 3 and len(body) > 35:
            sub_parts = [s.strip() for s in body.split(",") if s.strip()]

        for sp in sub_parts:
            if _is_noise_line(sp):
                continue
            # Check for explicit inline impact tag like "Impact - Shivam Dube"
            inline_imp = False
            imp_role = in_impact_mode
            if re.match(r"^\s*(?:bat(?:ting)?\s*imp(?:act)?|bowl(?:ing)?\s*imp(?:act)?|imp(?:act)?\s*(?:player|sub)?)\s*[:\-–—]", sp, re.IGNORECASE):
                inline_imp = True
                if _BATTING_IMPACT_RE.search(sp):
                    imp_role = "batting"
                elif _BOWLING_IMPACT_RE.search(sp):
                    imp_role = "bowling"
                else:
                    imp_role = "general"
                sp = re.split(r"[:\-–—]", sp, maxsplit=1)[1].strip()

            p_name, flags = _strip_role_tokens(sp)
            if not p_name or len(p_name) < 2 or _is_noise_line(p_name):
                continue
            # Skip non-player summary lines like "Total 12 players" or "Purse left 5 cr"
            if re.search(r"\b(?:total|purse|budget|spent|remaining|left|players|overseas|rule|auction)\b", p_name, re.IGNORECASE):
                continue

            if cur_team is None:
                cur_team = _start_team(cur_sender or f"Participant {len(teams_raw) + 1}")

            is_imp = inline_imp or (flags["impact_role"] is not None) or (in_impact_mode is not None)
            cur_team["raw_entries"].append({
                "raw_line": sp,
                "clean_name": p_name,
                "is_impact": is_imp,
                "impact_role": flags["impact_role"] or imp_role or ("general" if is_imp else None),
                "is_captain": flags["is_captain"],
                "is_wicketkeeper": flags["is_wicketkeeper"],
                "is_overseas_hint": flags["is_overseas_hint"],
            })

    # Discard empty pseudo-teams
    teams_raw = [t for t in teams_raw if len(t["raw_entries"]) > 0]

    # Resolve every player entry & validate every team
    parsed_teams: list[dict[str, Any]] = []
    global_counts: dict[int, list[str]] = {}
    summary = {
        "teams_count": len(teams_raw),
        "total_entries": 0,
        "matched_exact": 0,
        "auto_corrected": 0,
        "ambiguous": 0,
        "unrecognized": 0,
    }

    for t in teams_raw:
        players_out = []
        bat_order = 0
        seen_in_team: set[int] = set()
        cap_count = 0
        wk_count = 0
        os_xi_count = 0
        imp_count = 0
        warnings: list[str] = []

        for entry in t["raw_entries"]:
            summary["total_entries"] += 1
            res = matcher.resolve(entry["clean_name"])
            status = res["status"]
            if status == "matched":
                summary["matched_exact"] += 1
            elif status == "auto_corrected":
                summary["auto_corrected"] += 1
            elif status == "ambiguous":
                summary["ambiguous"] += 1
            else:
                summary["unrecognized"] += 1

            mp = res.get("matched_player")
            if not entry["is_impact"]:
                bat_order += 1
                this_order = bat_order
            else:
                imp_count += 1
                this_order = None

            is_dup_team = False
            if mp:
                if mp["id"] in seen_in_team:
                    is_dup_team = True
                    warnings.append(f"Duplicate player inside squad: {mp['official_name']}")
                seen_in_team.add(mp["id"])
                global_counts.setdefault(mp["id"], []).append(t["owner_name"])
                if not entry["is_impact"] and mp["is_overseas"]:
                    os_xi_count += 1
                if entry["is_wicketkeeper"] or (mp["is_wicketkeeper"] and not entry["is_impact"]):
                    wk_count += 1
            elif entry["is_wicketkeeper"]:
                wk_count += 1
            elif entry["is_overseas_hint"] and not entry["is_impact"]:
                os_xi_count += 1

            if entry["is_captain"]:
                cap_count += 1

            players_out.append({
                "entry_id": f"{t['short_code']}-{len(players_out) + 1}",
                "raw_input": entry["raw_line"],
                "clean_input": entry["clean_name"],
                "batting_order": this_order,
                "is_impact": entry["is_impact"],
                "impact_role": entry["impact_role"],
                "is_captain": entry["is_captain"],
                "is_wicketkeeper": entry["is_wicketkeeper"] or bool(mp and mp["is_wicketkeeper"]),
                "is_overseas_hint": entry["is_overseas_hint"],
                "is_duplicate_in_team": is_dup_team,
                "resolution_status": status,
                "confidence": res["confidence"],
                "corrected_from": res.get("corrected_from"),
                "reason": res.get("reason"),
                "matched_player": mp,
                "suggested_player_id": res.get("suggested_player_id"),
                "candidates": res["candidates"],
            })

        xi_count = sum(1 for p in players_out if not p["is_impact"])
        if xi_count < 11:
            warnings.append(f"Only {xi_count} starters in Playing XI (minimum 11 required).")
        elif xi_count > 11:
            warnings.append(f"{xi_count} non-impact starters listed (expected 11).")
        if os_xi_count > 4:
            warnings.append(f"Overseas violation: {os_xi_count} overseas starters in XI (max 4).")
        if cap_count == 0:
            warnings.append("Missing Captain (C) designation.")
        if wk_count == 0:
            warnings.append("Missing Wicketkeeper (WK) designation.")
        amb_cnt = sum(1 for p in players_out if p["resolution_status"] == "ambiguous")
        unr_cnt = sum(1 for p in players_out if p["resolution_status"] == "unrecognized")
        if amb_cnt:
            warnings.append(f"{amb_cnt} ambiguous player name(s) need confirmation.")
        if unr_cnt:
            warnings.append(f"{unr_cnt} unrecognized name(s) need manual selection.")

        parsed_teams.append({
            "owner_name": t["owner_name"],
            "team_name": t["team_name"],
            "short_code": t["short_code"],
            "xi_count": xi_count,
            "impact_count": imp_count,
            "overseas_xi_count": os_xi_count,
            "captain_count": cap_count,
            "wicketkeeper_count": wk_count,
            "warnings": warnings,
            "players": players_out,
        })

    cross_dups = [
        {"player_id": pid, "player_name": matcher.by_id[pid].official_name, "teams": sorted(set(tnames))}
        for pid, tnames in global_counts.items()
        if len(set(tnames)) > 1
    ]

    return {
        "summary": summary,
        "cross_team_duplicates": cross_dups,
        "teams": parsed_teams,
    }
