from datetime import datetime, date, timezone
from typing import Optional
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_url: Mapped[str] = mapped_column(String(500), nullable=False)
    competition: Mapped[str] = mapped_column(String(100), nullable=False)
    season_range: Mapped[Optional[str]] = mapped_column(String(64))
    format_type: Mapped[str] = mapped_column(String(32), default="T20")  # T20, 100-ball, ODI, Test
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    statistical_cutoff_date: Mapped[Optional[date]] = mapped_column(Date)
    reliability_score: Mapped[float] = mapped_column(Float, default=0.95)  # 0..1
    license: Mapped[str] = mapped_column(String(200), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(40), default="verified")  # verified, partial, pending, blocked
    matches_ingested: Mapped[int] = mapped_column(Integer, default=0)
    missing_data_notes: Mapped[Optional[str]] = mapped_column(Text)
    checksum_sha256: Mapped[Optional[str]] = mapped_column(String(64))


class Player(Base):
    __tablename__ = "players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cricsheet_id: Mapped[Optional[str]] = mapped_column(String(32), unique=True, index=True)
    espn_id: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    official_name: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    unique_name: Mapped[str] = mapped_column(String(180), nullable=False, unique=True, index=True)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    nationality: Mapped[Optional[str]] = mapped_column(String(80), index=True)
    is_indian: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_overseas: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    is_capped: Mapped[Optional[bool]] = mapped_column(Boolean, index=True)  # None = unknown
    capped_status_source: Mapped[Optional[str]] = mapped_column(String(100))

    # Roles & technical profile (inferred from verified match participation + metadata)
    primary_role: Mapped[str] = mapped_column(String(40), default="Unknown", index=True)
    secondary_role: Mapped[Optional[str]] = mapped_column(String(40))
    typical_batting_position: Mapped[Optional[float]] = mapped_column(Float)  # mean batting position
    batting_band: Mapped[Optional[str]] = mapped_column(String(32))  # opener, top_order, middle_order, finisher, lower_order
    batting_hand: Mapped[Optional[str]] = mapped_column(String(24))  # RHB, LHB, None if unknown
    bowling_style: Mapped[Optional[str]] = mapped_column(String(64))  # e.g., Pace, Spin, Right-arm fast, etc.
    bowling_family: Mapped[Optional[str]] = mapped_column(String(24))  # pace, spin, none, unknown
    is_wicketkeeper: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_active_recent: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    availability_status: Mapped[str] = mapped_column(String(32), default="available")  # available, injured, doubtful, unavailable
    availability_note: Mapped[Optional[str]] = mapped_column(Text)

    # Precomputed aggregate ratings (out of 10, strictly reproducible)
    overall_rating: Mapped[Optional[float]] = mapped_column(Float, index=True)
    proven_rating: Mapped[Optional[float]] = mapped_column(Float)
    potential_rating: Mapped[Optional[float]] = mapped_column(Float)
    batting_rating: Mapped[Optional[float]] = mapped_column(Float)
    bowling_rating: Mapped[Optional[float]] = mapped_column(Float)
    recent_form_rating: Mapped[Optional[float]] = mapped_column(Float)
    rating_uncertainty: Mapped[Optional[float]] = mapped_column(Float)  # +/- 95% CI
    data_confidence: Mapped[float] = mapped_column(Float, default=0.0)  # 0..1
    total_t20_matches: Mapped[int] = mapped_column(Integer, default=0, index=True)
    total_ipl_matches: Mapped[int] = mapped_column(Integer, default=0, index=True)
    total_t20i_matches: Mapped[int] = mapped_column(Integer, default=0)
    last_match_date: Mapped[Optional[date]] = mapped_column(Date, index=True)

    # Detailed reproducible breakdown & missing data flags
    rating_breakdown: Mapped[Optional[dict]] = mapped_column(JSON)
    missing_fields: Mapped[Optional[list]] = mapped_column(JSON)
    source_references: Mapped[Optional[list]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    aliases: Mapped[list["PlayerAlias"]] = relationship(back_populates="player", cascade="all, delete-orphan")
    competition_stats: Mapped[list["PlayerCompetitionStat"]] = relationship(back_populates="player", cascade="all, delete-orphan")
    season_stats: Mapped[list["PlayerSeasonStat"]] = relationship(back_populates="player", cascade="all, delete-orphan")


class PlayerAlias(Base):
    __tablename__ = "player_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    alias_name: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    normalized_alias: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), default="cricsheet")

    player: Mapped["Player"] = relationship(back_populates="aliases")

    __table_args__ = (UniqueConstraint("player_id", "normalized_alias", name="uq_player_alias"),)


class PlayerCompetitionStat(Base):
    __tablename__ = "player_competition_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    competition_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    window_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    # window_type: 'career_t20', 'ipl_last3', 'recent_12m', 'other_t20', 'international_t20', 'hundred', 'comp:<CODE>'
    format_type: Mapped[str] = mapped_column(String(24), default="T20")
    cutoff_date: Mapped[Optional[date]] = mapped_column(Date)

    matches: Mapped[int] = mapped_column(Integer, default=0)
    # Batting
    bat_innings: Mapped[int] = mapped_column(Integer, default=0)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    balls_faced: Mapped[int] = mapped_column(Integer, default=0)
    dismissals: Mapped[int] = mapped_column(Integer, default=0)
    not_outs: Mapped[int] = mapped_column(Integer, default=0)
    highest_score: Mapped[Optional[int]] = mapped_column(Integer)
    fifties: Mapped[int] = mapped_column(Integer, default=0)
    hundreds: Mapped[int] = mapped_column(Integer, default=0)
    fours: Mapped[int] = mapped_column(Integer, default=0)
    sixes: Mapped[int] = mapped_column(Integer, default=0)
    bat_dots: Mapped[int] = mapped_column(Integer, default=0)
    bat_avg: Mapped[Optional[float]] = mapped_column(Float)
    bat_sr: Mapped[Optional[float]] = mapped_column(Float)
    boundary_pct: Mapped[Optional[float]] = mapped_column(Float)
    six_pct: Mapped[Optional[float]] = mapped_column(Float)
    bat_dot_pct: Mapped[Optional[float]] = mapped_column(Float)
    expected_runs_above_bench: Mapped[Optional[float]] = mapped_column(Float)
    batting_consistency: Mapped[Optional[float]] = mapped_column(Float)  # lower CV / higher score
    avg_bat_position: Mapped[Optional[float]] = mapped_column(Float)

    # Phase batting: PP (1-6), Mid (7-15), Death (16-20)
    pp_runs: Mapped[int] = mapped_column(Integer, default=0)
    pp_balls: Mapped[int] = mapped_column(Integer, default=0)
    pp_outs: Mapped[int] = mapped_column(Integer, default=0)
    mid_runs: Mapped[int] = mapped_column(Integer, default=0)
    mid_balls: Mapped[int] = mapped_column(Integer, default=0)
    mid_outs: Mapped[int] = mapped_column(Integer, default=0)
    death_runs: Mapped[int] = mapped_column(Integer, default=0)
    death_balls: Mapped[int] = mapped_column(Integer, default=0)
    death_outs: Mapped[int] = mapped_column(Integer, default=0)

    # Situational batting
    chase_runs: Mapped[int] = mapped_column(Integer, default=0)
    chase_balls: Mapped[int] = mapped_column(Integer, default=0)
    chase_outs: Mapped[int] = mapped_column(Integer, default=0)
    india_bat_runs: Mapped[int] = mapped_column(Integer, default=0)
    india_bat_balls: Mapped[int] = mapped_column(Integer, default=0)
    pressure_bat_runs: Mapped[int] = mapped_column(Integer, default=0)
    pressure_bat_balls: Mapped[int] = mapped_column(Integer, default=0)
    vs_pace_runs: Mapped[Optional[int]] = mapped_column(Integer)
    vs_pace_balls: Mapped[Optional[int]] = mapped_column(Integer)
    vs_spin_runs: Mapped[Optional[int]] = mapped_column(Integer)
    vs_spin_balls: Mapped[Optional[int]] = mapped_column(Integer)

    # Bowling
    bowl_innings: Mapped[int] = mapped_column(Integer, default=0)
    balls_bowled: Mapped[int] = mapped_column(Integer, default=0)
    runs_conceded: Mapped[int] = mapped_column(Integer, default=0)
    wickets: Mapped[int] = mapped_column(Integer, default=0)
    bowl_dots: Mapped[int] = mapped_column(Integer, default=0)
    bowl_fours: Mapped[int] = mapped_column(Integer, default=0)
    bowl_sixes: Mapped[int] = mapped_column(Integer, default=0)
    wides: Mapped[int] = mapped_column(Integer, default=0)
    noballs: Mapped[int] = mapped_column(Integer, default=0)
    bowl_avg: Mapped[Optional[float]] = mapped_column(Float)
    bowl_econ: Mapped[Optional[float]] = mapped_column(Float)
    bowl_sr: Mapped[Optional[float]] = mapped_column(Float)
    bowl_dot_pct: Mapped[Optional[float]] = mapped_column(Float)
    bowl_boundary_pct: Mapped[Optional[float]] = mapped_column(Float)
    runs_prevented: Mapped[Optional[float]] = mapped_column(Float)
    wicket_consistency: Mapped[Optional[float]] = mapped_column(Float)

    # Phase bowling
    pp_bowl_balls: Mapped[int] = mapped_column(Integer, default=0)
    pp_bowl_runs: Mapped[int] = mapped_column(Integer, default=0)
    pp_bowl_wkts: Mapped[int] = mapped_column(Integer, default=0)
    pp_bowl_dots: Mapped[int] = mapped_column(Integer, default=0)
    mid_bowl_balls: Mapped[int] = mapped_column(Integer, default=0)
    mid_bowl_runs: Mapped[int] = mapped_column(Integer, default=0)
    mid_bowl_wkts: Mapped[int] = mapped_column(Integer, default=0)
    mid_bowl_dots: Mapped[int] = mapped_column(Integer, default=0)
    death_bowl_balls: Mapped[int] = mapped_column(Integer, default=0)
    death_bowl_runs: Mapped[int] = mapped_column(Integer, default=0)
    death_bowl_wkts: Mapped[int] = mapped_column(Integer, default=0)
    death_bowl_dots: Mapped[int] = mapped_column(Integer, default=0)

    # Situational bowling
    india_bowl_balls: Mapped[int] = mapped_column(Integer, default=0)
    india_bowl_runs: Mapped[int] = mapped_column(Integer, default=0)
    india_bowl_wkts: Mapped[int] = mapped_column(Integer, default=0)
    pressure_bowl_balls: Mapped[int] = mapped_column(Integer, default=0)
    pressure_bowl_runs: Mapped[int] = mapped_column(Integer, default=0)
    pressure_bowl_wkts: Mapped[int] = mapped_column(Integer, default=0)

    # Impact scores (0..100 normalized within role/window)
    batting_impact: Mapped[Optional[float]] = mapped_column(Float)
    bowling_impact: Mapped[Optional[float]] = mapped_column(Float)
    finishing_index: Mapped[Optional[float]] = mapped_column(Float)
    source_code: Mapped[str] = mapped_column(String(64), default="cricsheet")

    player: Mapped["Player"] = relationship(back_populates="competition_stats")

    __table_args__ = (
        UniqueConstraint("player_id", "competition_code", "window_type", name="uq_player_comp_window"),
    )


class PlayerSeasonStat(Base):
    __tablename__ = "player_season_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    competition_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    season: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    matches: Mapped[int] = mapped_column(Integer, default=0)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    balls_faced: Mapped[int] = mapped_column(Integer, default=0)
    dismissals: Mapped[int] = mapped_column(Integer, default=0)
    bat_sr: Mapped[Optional[float]] = mapped_column(Float)
    bat_avg: Mapped[Optional[float]] = mapped_column(Float)
    wickets: Mapped[int] = mapped_column(Integer, default=0)
    balls_bowled: Mapped[int] = mapped_column(Integer, default=0)
    runs_conceded: Mapped[int] = mapped_column(Integer, default=0)
    bowl_econ: Mapped[Optional[float]] = mapped_column(Float)
    season_rating: Mapped[Optional[float]] = mapped_column(Float)

    player: Mapped["Player"] = relationship(back_populates="season_stats")

    __table_args__ = (
        UniqueConstraint("player_id", "competition_code", "season", name="uq_player_comp_season"),
    )


class PlayerMatchup(Base):
    __tablename__ = "player_matchups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batter_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    bowler_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    balls: Mapped[int] = mapped_column(Integer, default=0)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    dismissals: Mapped[int] = mapped_column(Integer, default=0)
    dots: Mapped[int] = mapped_column(Integer, default=0)
    fours: Mapped[int] = mapped_column(Integer, default=0)
    sixes: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        UniqueConstraint("batter_id", "bowler_id", name="uq_batter_bowler_matchup"),
        Index("ix_matchup_batter_balls", "batter_id", "balls"),
    )


class DataConflict(Base):
    __tablename__ = "data_conflicts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)  # player, match, stat
    entity_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    conflict_type: Mapped[str] = mapped_column(String(64), nullable=False)  # similar_name, source_mismatch, missing_meta
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_a: Mapped[Optional[str]] = mapped_column(String(100))
    source_b: Mapped[Optional[str]] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(32), default="open")  # open, resolved, ignored
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ResearchJob(Base):
    __tablename__ = "research_jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    job_type: Mapped[str] = mapped_column(String(64), nullable=False)  # ingest, analytics, validate, simulate, backtest
    status: Mapped[str] = mapped_column(String(32), default="queued")  # queued, running, completed, failed
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[Optional[str]] = mapped_column(Text)
    result_summary: Mapped[Optional[dict]] = mapped_column(JSON)
    error: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)
