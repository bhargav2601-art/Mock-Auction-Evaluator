from datetime import datetime, date, timezone
from typing import Optional
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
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


class AuctionSession(Base):
    __tablename__ = "auction_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    season_label: Mapped[str] = mapped_column(String(32), default="IPL 2026")
    status: Mapped[str] = mapped_column(String(32), default="draft")  # draft, finalized, evaluated
    is_sample_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    # Configurable rules (defaults match verified IPL 2025-27 regulations)
    rules: Mapped[dict] = mapped_column(JSON, default=dict)
    methodology_version: Mapped[str] = mapped_column(String(32), default="IPL-SI-v1.0")
    statistical_cutoff_date: Mapped[Optional[date]] = mapped_column(Date)
    finalized_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    teams: Mapped[list["Team"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    snapshots: Mapped[list["EvaluationSnapshot"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("auction_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    short_code: Mapped[str] = mapped_column(String(12), nullable=False)
    primary_color: Mapped[str] = mapped_column(String(16), default="#1d4ed8")
    secondary_color: Mapped[str] = mapped_column(String(16), default="#f59e0b")
    logo_emoji: Mapped[Optional[str]] = mapped_column(String(16))
    purse_crore: Mapped[float] = mapped_column(Float, default=120.0)
    is_submitted: Mapped[bool] = mapped_column(Boolean, default=False)
    submission_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    session: Mapped["AuctionSession"] = relationship(back_populates="teams")
    squad_members: Mapped[list["SquadMember"]] = relationship(back_populates="team", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("session_id", "short_code", name="uq_session_team_code"),)


class SquadMember(Base):
    __tablename__ = "squad_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False, index=True)
    price_crore: Mapped[Optional[float]] = mapped_column(Float)
    acquisition_type: Mapped[str] = mapped_column(String(24), default="auction")  # auction, retained, rtm, trade
    is_captain: Mapped[bool] = mapped_column(Boolean, default=False)
    is_vice_captain: Mapped[bool] = mapped_column(Boolean, default=False)
    is_wicketkeeper_override: Mapped[Optional[bool]] = mapped_column(Boolean)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    team: Mapped["Team"] = relationship(back_populates="squad_members")

    __table_args__ = (UniqueConstraint("team_id", "player_id", name="uq_team_player"),)


class EvaluationSnapshot(Base):
    __tablename__ = "evaluation_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("auction_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    methodology_version: Mapped[str] = mapped_column(String(32), nullable=False)
    data_version: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    statistical_cutoff_date: Mapped[Optional[date]] = mapped_column(Date)
    frozen_rules: Mapped[dict] = mapped_column(JSON, nullable=False)
    frozen_squad_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    winner_team_id: Mapped[Optional[int]] = mapped_column(Integer)
    runner_up_team_id: Mapped[Optional[int]] = mapped_column(Integer)
    close_margin_triggered: Mapped[bool] = mapped_column(Boolean, default=False)
    tie_breaker_used: Mapped[Optional[str]] = mapped_column(String(100))
    verification_report: Mapped[dict] = mapped_column(JSON, default=dict)
    simulation_results: Mapped[Optional[dict]] = mapped_column(JSON)
    pitch_rankings: Mapped[Optional[dict]] = mapped_column(JSON)
    ai_summary: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    session: Mapped["AuctionSession"] = relationship(back_populates="snapshots")
    team_evaluations: Mapped[list["TeamEvaluation"]] = relationship(back_populates="snapshot", cascade="all, delete-orphan")


class TeamEvaluation(Base):
    __tablename__ = "team_evaluations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("evaluation_snapshots.id", ondelete="CASCADE"), nullable=False, index=True)
    team_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    team_name: Mapped[str] = mapped_column(String(120), nullable=False)
    team_code: Mapped[str] = mapped_column(String(12), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)  # full precision, out of 100
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_legal_xi: Mapped[bool] = mapped_column(Boolean, default=True)

    # Fixed 100-point categories
    category_scores: Mapped[dict] = mapped_column(JSON, nullable=False)
    # 7 tactical XIs + Impact Player + Bench + Exclusions
    playing_xis: Mapped[dict] = mapped_column(JSON, nullable=False)
    # 10 pitch/condition ratings out of 10
    pitch_ratings: Mapped[dict] = mapped_column(JSON, nullable=False)
    # Strengths, weaknesses, narrative
    tactical_summary: Mapped[dict] = mapped_column(JSON, nullable=False)
    # Immutable snapshot of squad players and their ratings at eval time
    frozen_squad_players: Mapped[list] = mapped_column(JSON, nullable=False)

    snapshot: Mapped["EvaluationSnapshot"] = relationship(back_populates="team_evaluations")


class EvaluationAuditLog(Base):
    __tablename__ = "evaluation_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[Optional[int]] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    actor: Mapped[str] = mapped_column(String(80), default="system")
    details: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
