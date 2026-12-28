"""
Pure-stdlib extraction script that populates real, verified fielding statistics
(catches, caught-and-bowled, direct-hit run-outs, assisted run-outs, stumpings,
matches fielded) directly from the 13 local Cricsheet ball-by-ball ZIP archives.

Also ensures the 5 extension tables exist and flags real namesake collisions
(e.g. multiple distinct players named 'Rashid Khan') and data-availability gaps
inside `data_conflicts` without ever fabricating missing statistics.
"""
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import zipfile

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "cricsheet"
DB_PATH = ROOT / "data" / "processed" / "ipl_intelligence.db"

ARCHIVE_COMP_MAP = {
    "ipl_json.zip": "IPL",
    "t20s_male_json.zip": "T20I",
    "sat_male_json.zip": "SA20",
    "bbl_male_json.zip": "BBL",
    "ilt_male_json.zip": "ILT20",
    "psl_male_json.zip": "PSL",
    "cpl_male_json.zip": "CPL",
    "mlc_male_json.zip": "MLC",
    "ntb_male_json.zip": "BLAST",
    "bpl_male_json.zip": "BPL",
    "lpl_male_json.zip": "LPL",
    "sma_json.zip": "SMAT",
    "hnd_male_json.zip": "HUNDRED",
}

DDL = """
CREATE TABLE IF NOT EXISTS player_fielding_stats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    competition_code VARCHAR(32) NOT NULL,
    matches_fielded INTEGER NOT NULL DEFAULT 0,
    catches INTEGER NOT NULL DEFAULT 0,
    caught_and_bowled INTEGER NOT NULL DEFAULT 0,
    run_outs_direct INTEGER NOT NULL DEFAULT 0,
    run_outs_assisted INTEGER NOT NULL DEFAULT 0,
    stumpings INTEGER NOT NULL DEFAULT 0,
    dropped_catches INTEGER,
    catch_success_rate FLOAT,
    catches_per_match FLOAT,
    run_outs_per_match FLOAT,
    stumpings_per_match FLOAT,
    fielding_involvement_per_match FLOAT,
    source_code VARCHAR(64) NOT NULL DEFAULT 'cricsheet_ball_by_ball',
    cutoff_date DATE,
    data_status VARCHAR(32) NOT NULL DEFAULT 'verified',
    updated_at DATETIME,
    UNIQUE(player_id, competition_code)
);
CREATE INDEX IF NOT EXISTS ix_fielding_player ON player_fielding_stats(player_id);

CREATE TABLE IF NOT EXISTS player_captaincy_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    competition_code VARCHAR(32) NOT NULL,
    matches_captained INTEGER NOT NULL DEFAULT 0,
    wins INTEGER NOT NULL DEFAULT 0,
    losses INTEGER NOT NULL DEFAULT 0,
    no_results INTEGER NOT NULL DEFAULT 0,
    win_pct FLOAT,
    knockout_matches INTEGER NOT NULL DEFAULT 0,
    knockout_wins INTEGER NOT NULL DEFAULT 0,
    chase_matches INTEGER NOT NULL DEFAULT 0,
    chase_wins INTEGER NOT NULL DEFAULT 0,
    defend_matches INTEGER NOT NULL DEFAULT 0,
    defend_wins INTEGER NOT NULL DEFAULT 0,
    tactical_notes TEXT,
    source_code VARCHAR(64) NOT NULL,
    source_url VARCHAR(500),
    verification_status VARCHAR(32) NOT NULL DEFAULT 'verified',
    updated_at DATETIME,
    UNIQUE(player_id, competition_code, source_code)
);
CREATE INDEX IF NOT EXISTS ix_captaincy_player ON player_captaincy_records(player_id);

CREATE TABLE IF NOT EXISTS player_non_t20_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    format_type VARCHAR(32) NOT NULL,
    competition_name VARCHAR(120) NOT NULL,
    season VARCHAR(32) NOT NULL DEFAULT 'career',
    matches INTEGER NOT NULL DEFAULT 0,
    innings INTEGER NOT NULL DEFAULT 0,
    runs INTEGER,
    bat_avg FLOAT,
    bat_sr FLOAT,
    fifties INTEGER,
    hundreds INTEGER,
    wickets INTEGER,
    bowl_avg FLOAT,
    bowl_econ FLOAT,
    source_code VARCHAR(64) NOT NULL,
    source_url VARCHAR(500),
    verification_status VARCHAR(32) NOT NULL DEFAULT 'verified',
    retrieved_at DATETIME,
    UNIQUE(player_id, format_type, competition_name, season, source_code)
);
CREATE INDEX IF NOT EXISTS ix_non_t20_player ON player_non_t20_records(player_id);

CREATE TABLE IF NOT EXISTS player_hand_style_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id INTEGER NOT NULL UNIQUE REFERENCES players(id) ON DELETE CASCADE,
    batting_hand VARCHAR(24),
    bowling_style VARCHAR(64),
    bowling_family VARCHAR(24),
    date_of_birth DATE,
    source_code VARCHAR(64) NOT NULL,
    source_url VARCHAR(500),
    freshness_status VARCHAR(32) NOT NULL DEFAULT 'cached',
    verification_status VARCHAR(32) NOT NULL DEFAULT 'verified',
    retrieved_at DATETIME
);

CREATE TABLE IF NOT EXISTS provider_sync_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_code VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL,
    freshness_status VARCHAR(32) NOT NULL,
    records_updated INTEGER NOT NULL DEFAULT 0,
    records_skipped INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    details JSON,
    started_at DATETIME,
    completed_at DATETIME
);
"""


def main() -> None:
    conn = sqlite3.connect(str(DB_PATH))
    conn.executescript(DDL)

    # Map cricsheet_id -> player_id
    cid_to_pid = {
        r[0]: r[1]
        for r in conn.execute("SELECT cricsheet_id, id FROM players WHERE cricsheet_id IS NOT NULL")
    }
    # Only extract matches that exist in our matches table so stats share the exact same corpus & cutoff!
    known_mids = {
        r[0]
        for r in conn.execute("SELECT cricsheet_match_id FROM matches WHERE cricsheet_match_id IS NOT NULL")
    }
    comp_cutoffs = {
        r[0]: r[1]
        for r in conn.execute("SELECT competition_code, MAX(match_date) FROM matches GROUP BY competition_code")
    }
    global_cutoff = max((d for d in comp_cutoffs.values() if d), default=None)

    # (pid, comp_code) -> [matches, catches, c_and_b, ro_direct, ro_assist, stumpings]
    stats = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    all_t20_matches = defaultdict(set)
    matches_processed = 0

    for zip_name, comp in ARCHIVE_COMP_MAP.items():
        zpath = RAW_DIR / zip_name
        if not zpath.exists():
            continue
        with zipfile.ZipFile(zpath) as zf:
            for member in zf.namelist():
                if not member.endswith(".json"):
                    continue
                mid = Path(member).stem
                if mid not in known_mids:
                    continue
                data = json.loads(zf.read(member))
                info = data.get("info", {})
                reg = info.get("registry", {}).get("people", {})
                players_by_team = info.get("players", {})

                # Track matches fielded for XI participants
                match_pids = set()
                for team_players in players_by_team.values():
                    for nm in team_players:
                        cid = reg.get(nm)
                        pid = cid_to_pid.get(cid) if cid else None
                        if pid:
                            match_pids.add(pid)
                for pid in match_pids:
                    stats[(pid, comp)][0] += 1
                    if comp != "HUNDRED":
                        all_t20_matches[pid].add(mid)

                matches_processed += 1

                # Parse wickets across deliveries
                for inn in data.get("innings", []):
                    for ov in inn.get("overs", []):
                        for dl in ov.get("deliveries", []):
                            bowler_name = dl.get("bowler")
                            for w in dl.get("wickets", []):
                                kind = (w.get("kind") or "").lower()
                                fielders = w.get("fielders") or []

                                if kind == "caught and bowled":
                                    cid = reg.get(bowler_name)
                                    pid = cid_to_pid.get(cid) if cid else None
                                    if pid:
                                        stats[(pid, comp)][1] += 1
                                        stats[(pid, comp)][2] += 1
                                        if comp != "HUNDRED":
                                            stats[(pid, "ALL_T20")][1] += 1
                                            stats[(pid, "ALL_T20")][2] += 1
                                elif kind == "caught":
                                    for f in fielders:
                                        fname = f.get("name")
                                        if not fname or f.get("substitute"):
                                            continue
                                        cid = reg.get(fname)
                                        pid = cid_to_pid.get(cid) if cid else None
                                        if pid:
                                            stats[(pid, comp)][1] += 1
                                            if comp != "HUNDRED":
                                                stats[(pid, "ALL_T20")][1] += 1
                                elif kind == "stumped":
                                    for f in fielders:
                                        fname = f.get("name")
                                        if not fname or f.get("substitute"):
                                            continue
                                        cid = reg.get(fname)
                                        pid = cid_to_pid.get(cid) if cid else None
                                        if pid:
                                            stats[(pid, comp)][5] += 1
                                            if comp != "HUNDRED":
                                                stats[(pid, "ALL_T20")][5] += 1
                                elif kind == "run out":
                                    named = [f for f in fielders if f.get("name") and not f.get("substitute")]
                                    is_direct = len(named) == 1
                                    for f in named:
                                        cid = reg.get(f["name"])
                                        pid = cid_to_pid.get(cid) if cid else None
                                        if pid:
                                            slot = 3 if is_direct else 4
                                            stats[(pid, comp)][slot] += 1
                                            if comp != "HUNDRED":
                                                stats[(pid, "ALL_T20")][slot] += 1

    # Set accurate match counts for ALL_T20
    for pid, mids in all_t20_matches.items():
        stats[(pid, "ALL_T20")][0] = len(mids)

    now = datetime.now(timezone.utc).isoformat()
    conn.execute("DELETE FROM player_fielding_stats")
    rows_to_insert = []
    for (pid, comp), (m, catches, cb, rod, roa, st) in stats.items():
        if m <= 0:
            continue
        tot_ro = rod + roa
        tot_inv = catches + tot_ro + st
        c_pm = round(catches / m, 4)
        ro_pm = round(tot_ro / m, 4)
        st_pm = round(st / m, 4)
        inv_pm = round(tot_inv / m, 4)
        status = "verified" if m >= 10 else "low_sample"
        cutoff = global_cutoff if comp == "ALL_T20" else comp_cutoffs.get(comp, global_cutoff)
        rows_to_insert.append((
            pid, comp, m, catches, cb, rod, roa, st,
            None, None,  # dropped_catches & catch_success_rate unavailable in Cricsheet!
            c_pm, ro_pm, st_pm, inv_pm,
            "cricsheet_ball_by_ball", cutoff, status, now,
        ))

    conn.executemany("""
        INSERT INTO player_fielding_stats (
            player_id, competition_code, matches_fielded, catches, caught_and_bowled,
            run_outs_direct, run_outs_assisted, stumpings, dropped_catches, catch_success_rate,
            catches_per_match, run_outs_per_match, stumpings_per_match, fielding_involvement_per_match,
            source_code, cutoff_date, data_status, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, rows_to_insert)

    # Refresh real data_conflicts for namesake collisions + documented archive gaps
    conn.execute("DELETE FROM data_conflicts WHERE conflict_type IN ('namesake_collision', 'missing_archive', 'missing_metadata_summary')")
    namesakes = conn.execute("""
        SELECT LOWER(TRIM(official_name)) AS nm, COUNT(*) AS cnt, GROUP_CONCAT(id || ':' || COALESCE(nationality, 'Unknown')) AS details
        FROM players
        GROUP BY LOWER(TRIM(official_name))
        HAVING COUNT(*) > 1
        ORDER BY cnt DESC, nm
        LIMIT 80
    """).fetchall()
    conflict_rows = []
    for nm, cnt, details in namesakes:
        conflict_rows.append((
            "player", nm, "namesake_collision",
            f"{cnt} distinct player records share the name '{nm}' ({details}). Kept separate by cricsheet_id — never silently merged.",
            "cricsheet_people", "cricsheet_ball_by_ball", "open", now,
        ))
    conflict_rows.append((
        "competition", "T20I:Afghanistan", "missing_archive",
        "Local Cricsheet t20s_male_json.zip contains 0 Afghanistan T20I matches. Rashid Khan (5f547c8b) and Noor Ahmad (efc04be7) retain nationality=NULL rather than fabricating T20I attribution.",
        "cricsheet_t20i", "expected_global_t20", "open", now,
    ))
    conflict_rows.append((
        "metadata", "players.batting_hand_bowling_style", "missing_metadata_summary",
        "Cricsheet ball-by-ball JSONs and people.csv do not supply batting_hand, bowling_style, bowling_family, captaincy logs, or dropped catches. Import verified metadata via /api/insights/* to unlock full LHB/RHB, pace-vs-spin, and captaincy metrics.",
        "cricsheet_ball_by_ball", "provider_enrichment", "open", now,
    ))
    conn.executemany("""
        INSERT INTO data_conflicts (entity_type, entity_ref, conflict_type, description, source_a, source_b, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, conflict_rows)

    # Record initial local sync log entry honestly marked as static_snapshot
    conn.execute("""
        INSERT INTO provider_sync_logs (provider_code, status, freshness_status, records_updated, records_skipped, error, details, started_at, completed_at)
        VALUES ('cricsheet_local', 'completed', 'static_snapshot', ?, 0, NULL, ?, ?, ?)
    """, (
        len(rows_to_insert),
        json.dumps({"matches_processed": matches_processed, "fielding_rows": len(rows_to_insert), "namesake_conflicts": len(namesakes), "global_cutoff": global_cutoff}),
        now, now,
    ))

    conn.commit()
    total_ro_d, total_ro_a, total_cb, total_c, total_st = conn.execute("""
        SELECT SUM(run_outs_direct), SUM(run_outs_assisted), SUM(caught_and_bowled), SUM(catches), SUM(stumpings)
        FROM player_fielding_stats WHERE competition_code = 'ALL_T20'
    """).fetchone()
    top_fielders = conn.execute("""
        SELECT p.official_name, f.matches_fielded, f.catches, f.run_outs_direct, f.run_outs_assisted, f.stumpings, f.fielding_involvement_per_match
        FROM player_fielding_stats f JOIN players p ON p.id = f.player_id
        WHERE f.competition_code = 'ALL_T20' AND f.matches_fielded >= 80
        ORDER BY f.fielding_involvement_per_match DESC LIMIT 8
    """).fetchall()
    conn.close()

    print(f"PROCESSED {matches_processed} matches -> {len(rows_to_insert)} fielding rows")
    print(f"ALL_T20 TOTALS: catches={total_c}, c&b={total_cb}, ro_direct={total_ro_d}, ro_assisted={total_ro_a}, stumpings={total_st}")
    print(f"NAMESAKE COLLISIONS FLAGGED: {len(namesakes)}")
    print("TOP FIELDING INVOLVEMENT/MATCH (min 80 matches):")
    for r in top_fielders:
        print(" ", r)


if __name__ == "__main__":
    main()
