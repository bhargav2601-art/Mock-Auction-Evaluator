from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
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
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PlayerFieldingStat(Base):
    __tablename__ = "player_fielding_stats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    competition_code: Mapped[str] = mapped_column(String(32), nullable=False)
    matches_fielded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    catches: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    caught_and_bowled: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    run_outs_direct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    run_outs_assisted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stumpings: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Explicitly NULL when source does not track dropped catches (never fabricated!)
    dropped_catches: Mapped[Optional[int]] = mapped_column(Integer)
    catch_success_rate: Mapped[Optional[float]] = mapped_column(Float)
    catches_per_match: Mapped[Optional[float]] = mapped_column(Float)
    run_outs_per_match: Mapped[Optional[float]] = mapped_column(Float)
    stumpings_per_match: Mapped[Optional[float]] = mapped_column(Float)
    fielding_involvement_per_match: Mapped[Optional[float]] = mapped_column(Float)
    source_code: Mapped[str] = mapped_column(String(64), default="cricsheet_ball_by_ball", nullable=False)
    cutoff_date: Mapped[Optional[date]] = mapped_column(Date)
    data_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        UniqueConstraint("player_id", "competition_code", name="uq_fielding_player_comp"),
        Index("ix_fielding_player", "player_id"),
    )


class PlayerCaptaincyRecord(Base):
    __tablename__ = "player_captaincy_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    competition_code: Mapped[str] = mapped_column(String(32), nullable=False)
    matches_captained: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    losses: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    no_results: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    win_pct: Mapped[Optional[float]] = mapped_column(Float)
    knockout_matches: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    knockout_wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chase_matches: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chase_wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    defend_matches: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    defend_wins: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tactical_notes: Mapped[Optional[str]] = mapped_column(Text)
    source_code: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500))
    verification_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        UniqueConstraint("player_id", "competition_code", "source_code", name="uq_captaincy_player_comp_src"),
        Index("ix_captaincy_player", "player_id"),
    )


class PlayerNonT20Record(Base):
    __tablename__ = "player_non_t20_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    format_type: Mapped[str] = mapped_column(String(32), nullable=False)  # FC_RANJI, LIST_A_VHT, U19, INDIA_A, TEST, ODI
    competition_name: Mapped[str] = mapped_column(String(120), nullable=False)
    season: Mapped[str] = mapped_column(String(32), default="career", nullable=False)
    matches: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    innings: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    runs: Mapped[Optional[int]] = mapped_column(Integer)
    bat_avg: Mapped[Optional[float]] = mapped_column(Float)
    bat_sr: Mapped[Optional[float]] = mapped_column(Float)
    fifties: Mapped[Optional[int]] = mapped_column(Integer)
    hundreds: Mapped[Optional[int]] = mapped_column(Integer)
    wickets: Mapped[Optional[int]] = mapped_column(Integer)
    bowl_avg: Mapped[Optional[float]] = mapped_column(Float)
    bowl_econ: Mapped[Optional[float]] = mapped_column(Float)
    source_code: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500))
    verification_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    retrieved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "player_id", "format_type", "competition_name", "season", "source_code",
            name="uq_non_t20_player_fmt_comp_season_src",
        ),
        Index("ix_non_t20_player", "player_id"),
    )


class PlayerHandStyleCache(Base):
    __tablename__ = "player_hand_style_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), unique=True, nullable=False)
    batting_hand: Mapped[Optional[str]] = mapped_column(String(24))
    bowling_style: Mapped[Optional[str]] = mapped_column(String(64))
    bowling_family: Mapped[Optional[str]] = mapped_column(String(24))
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    source_code: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500))
    freshness_status: Mapped[str] = mapped_column(String(32), default="cached", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    retrieved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ProviderSyncLog(Base):
    __tablename__ = "provider_sync_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider_code: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # completed, skipped, unavailable, failed
    freshness_status: Mapped[str] = mapped_column(String(32), nullable=False)  # live, cached, static_snapshot, unavailable
    records_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    records_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[Optional[str]] = mapped_column(Text)
    details: Mapped[Optional[dict]] = mapped_column(JSON)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), default=_utcnow)
