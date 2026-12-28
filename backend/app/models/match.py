from datetime import date
from typing import Optional
from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class Competition(Base):
    __tablename__ = "competitions"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    format_type: Mapped[str] = mapped_column(String(24), default="T20")  # T20, 100-ball
    region: Mapped[str] = mapped_column(String(64), default="Global")
    strength_multiplier: Mapped[float] = mapped_column(Float, default=1.0)
    is_domestic_india: Mapped[bool] = mapped_column(Boolean, default=False)
    is_international: Mapped[bool] = mapped_column(Boolean, default=False)
    is_non_standard_format: Mapped[bool] = mapped_column(Boolean, default=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(300))


class Venue(Base):
    __tablename__ = "venues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    city: Mapped[Optional[str]] = mapped_column(String(100))
    country: Mapped[Optional[str]] = mapped_column(String(80))
    is_india: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    matches_count: Mapped[int] = mapped_column(Integer, default=0)
    avg_first_innings_score: Mapped[Optional[float]] = mapped_column(Float)
    avg_second_innings_score: Mapped[Optional[float]] = mapped_column(Float)
    avg_run_rate: Mapped[Optional[float]] = mapped_column(Float)
    chase_win_pct: Mapped[Optional[float]] = mapped_column(Float)
    pp_run_rate: Mapped[Optional[float]] = mapped_column(Float)
    mid_run_rate: Mapped[Optional[float]] = mapped_column(Float)
    death_run_rate: Mapped[Optional[float]] = mapped_column(Float)
    boundary_pct: Mapped[Optional[float]] = mapped_column(Float)
    profile_tag: Mapped[Optional[str]] = mapped_column(String(48))  # high_scoring, low_scoring, balanced, chasing_friendly


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cricsheet_match_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    competition_code: Mapped[str] = mapped_column(ForeignKey("competitions.code"), nullable=False, index=True)
    season: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    match_date: Mapped[Optional[date]] = mapped_column(Date, index=True)
    venue_id: Mapped[Optional[int]] = mapped_column(ForeignKey("venues.id"), index=True)
    team1: Mapped[str] = mapped_column(String(120), nullable=False)
    team2: Mapped[str] = mapped_column(String(120), nullable=False)
    toss_winner: Mapped[Optional[str]] = mapped_column(String(120))
    toss_decision: Mapped[Optional[str]] = mapped_column(String(24))
    winner: Mapped[Optional[str]] = mapped_column(String(120))
    win_by_runs: Mapped[Optional[int]] = mapped_column(Integer)
    win_by_wickets: Mapped[Optional[int]] = mapped_column(Integer)
    result_type: Mapped[str] = mapped_column(String(32), default="normal")  # normal, tie, no_result, dls
    stage: Mapped[Optional[str]] = mapped_column(String(64))  # Final, Qualifier, Eliminator, Semi Final, etc.
    is_knockout: Mapped[bool] = mapped_column(Boolean, default=False)
    is_india: Mapped[bool] = mapped_column(Boolean, default=False)
    innings1_runs: Mapped[Optional[int]] = mapped_column(Integer)
    innings1_wickets: Mapped[Optional[int]] = mapped_column(Integer)
    innings1_balls: Mapped[Optional[int]] = mapped_column(Integer)
    innings2_runs: Mapped[Optional[int]] = mapped_column(Integer)
    innings2_wickets: Mapped[Optional[int]] = mapped_column(Integer)
    innings2_balls: Mapped[Optional[int]] = mapped_column(Integer)
    player_of_match: Mapped[Optional[str]] = mapped_column(String(160))
    source_code: Mapped[str] = mapped_column(String(64), default="cricsheet")


class PlayerMatchPerformance(Base):
    __tablename__ = "player_match_performances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True)
    competition_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    season: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    match_date: Mapped[Optional[date]] = mapped_column(Date, index=True)
    team: Mapped[Optional[str]] = mapped_column(String(120))
    is_india: Mapped[bool] = mapped_column(Boolean, default=False)
    is_knockout: Mapped[bool] = mapped_column(Boolean, default=False)
    bat_position: Mapped[Optional[int]] = mapped_column(Integer)
    runs_scored: Mapped[int] = mapped_column(Integer, default=0)
    balls_faced: Mapped[int] = mapped_column(Integer, default=0)
    fours: Mapped[int] = mapped_column(Integer, default=0)
    sixes: Mapped[int] = mapped_column(Integer, default=0)
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False)
    balls_bowled: Mapped[int] = mapped_column(Integer, default=0)
    runs_conceded: Mapped[int] = mapped_column(Integer, default=0)
    wickets: Mapped[int] = mapped_column(Integer, default=0)
    catches: Mapped[int] = mapped_column(Integer, default=0)
    stumpings: Mapped[int] = mapped_column(Integer, default=0)
    wk_inferred: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (UniqueConstraint("player_id", "match_id", name="uq_player_match_perf"),)
