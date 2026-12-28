"""
Creates a clearly labeled DEMO mock auction session using 100% REAL players & verified
statistics from the latest IPL season in the ingested Cricsheet database.
No fabricated players or stats are created.
"""
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal
from app.models import AuctionSession, Match, Player, PlayerMatchPerformance, SquadMember, Team
from app.services.evaluation_orchestrator import finalize_and_evaluate_session

TEAM_META = {
    "Mumbai Indians": ("MI", "#004ba0", "#d1ab3e", "🔵"),
    "Chennai Super Kings": ("CSK", "#f9cd05", "#1c3c8c", "🟡"),
    "Royal Challengers Bengaluru": ("RCB", "#b91c1c", "#111827", "🔴"),
    "Kolkata Knight Riders": ("KKR", "#4c1d95", "#d4af37", "🟣"),
    "Sunrisers Hyderabad": ("SRH", "#ea580c", "#18181b", "🟠"),
    "Gujarat Titans": ("GT", "#1e3a5f", "#c9a227", "🔷"),
    "Delhi Capitals": ("DC", "#1d4ed8", "#dc2626", "🔷"),
    "Rajasthan Royals": ("RR", "#db2777", "#1e3a8a", "🩷"),
    "Punjab Kings": ("PBKS", "#dc2626", "#94a3b8", "🔴"),
    "Lucknow Super Giants": ("LSG", "#0284c7", "#f97316", "🩵"),
}


def main() -> None:
    db = SessionLocal()
    try:
        existing = db.query(AuctionSession).filter(AuctionSession.is_sample_demo.is_(True)).first()
        if existing:
            print(f"Sample demo session already exists (id={existing.id}) — skipping.")
            return

        # Pick the latest completed IPL season in our real Cricsheet corpus
        latest_match = (
            db.query(Match)
            .filter(Match.competition_code == "IPL")
            .order_by(Match.match_date.desc())
            .first()
        )
        if not latest_match:
            print("No IPL matches ingested yet — run ingest_data.py first.")
            return
        season = latest_match.season
        print(f"Building DEMO mock auction from real Cricsheet IPL season {season} rosters...")

        perfs = (
            db.query(PlayerMatchPerformance.team, PlayerMatchPerformance.player_id)
            .filter(
                PlayerMatchPerformance.competition_code == "IPL",
                PlayerMatchPerformance.season == season,
            )
            .all()
        )
        roster_counts: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        for team_name, pid in perfs:
            if team_name in TEAM_META:
                roster_counts[team_name][pid] += 1

        if not roster_counts:
            print("No matching rosters found for season", season)
            return

        sess = AuctionSession(
            name=f"Demo Evaluation — Real IPL {season} Squads",
            description=(
                f"Auto-generated demonstration auction populated purely with real players who appeared in "
                f"the IPL {season} season per Cricsheet ODC-By ball-by-ball scorecards. Auction prices are omitted "
                f"(NULL) because official price data is not included in Cricsheet."
            ),
            season_label=f"IPL {season}",
            is_sample_demo=True,
            rules={
                "overseas_xi_limit": 4,
                "overseas_squad_limit": 10,  # some historical seasons had replacement overseas players
                "min_squad_size": 11,
                "max_squad_size": 30,
                "min_bowling_options": 5,
                "require_wicketkeeper": True,
                "purse_crore": 120.0,
            },
        )
        db.add(sess)
        db.flush()

        # Select top 6 active teams (or all up to 10) for rich demo!
        for idx, (tname, pcounts) in enumerate(sorted(roster_counts.items())):
            code, c1, c2, emoji = TEAM_META[tname]
            t = Team(
                session_id=sess.id,
                name=tname,
                short_code=code,
                primary_color=c1,
                secondary_color=c2,
                logo_emoji=emoji,
                purse_crore=120.0,
                submission_order=idx + 1,
                is_submitted=True,
            )
            db.add(t)
            db.flush()
            # Keep up to 22 most-used real players in that team's season roster
            top_pids = [pid for pid, _ in sorted(pcounts.items(), key=lambda kv: -kv[1])[:22]]
            for pid in top_pids:
                db.add(SquadMember(
                    team_id=t.id,
                    player_id=pid,
                    price_crore=None,  # NEVER fabricate auction prices!
                    acquisition_type="demo_roster",
                    is_available=True,
                ))
        db.commit()

        snap = finalize_and_evaluate_session(db, sess.id, iterations=5000)
        print(f"Evaluated DEMO session id={sess.id}, snapshot id={snap.id}")
        for te in sorted(snap.team_evaluations, key=lambda x: x.rank):
            print(f"  #{te.rank} {te.team_name} ({te.team_code}): {te.total_score:.2f}/100 | legal={te.is_legal_xi}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
