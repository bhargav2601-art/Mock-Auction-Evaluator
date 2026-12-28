from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.cache import cache
from app.config import get_settings
from app.database import get_db
from app.models import AuctionSession, EvaluationAuditLog, Player, SquadMember, Team
from app.services.evaluation_orchestrator import finalize_and_evaluate_session
from app.services.import_export import parse_squad_import

router = APIRouter(prefix="/api/auctions", tags=["Mock Auction Workspace"])


class CreateSessionReq(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    description: Optional[str] = None
    season_label: str = "IPL 2026"
    rules: Optional[dict] = None


class CreateTeamReq(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    short_code: str = Field(..., min_length=2, max_length=10)
    primary_color: str = "#1d4ed8"
    secondary_color: str = "#f59e0b"
    logo_emoji: Optional[str] = "🏏"
    purse_crore: float = 120.0


class AddPlayerReq(BaseModel):
    player_id: int
    price_crore: Optional[float] = Field(None, ge=0, le=50)
    acquisition_type: str = "auction"
    is_captain: bool = False
    is_available: bool = True


class UpdateSquadMemberReq(BaseModel):
    price_crore: Optional[float] = Field(None, ge=0, le=50)
    is_captain: Optional[bool] = None
    is_wicketkeeper_override: Optional[bool] = None
    is_available: Optional[bool] = None


class FinalizeReq(BaseModel):
    iterations: int = Field(5000, ge=200, le=20000)
    evaluation_mode: str = Field("all_teams", pattern="^(all_teams|strict_ipl)$")


def _serialize_session(s: AuctionSession, db: Session) -> dict:
    all_pids = {sm.player_id for t in s.teams for sm in t.squad_members}
    pmap = {p.id: p for p in db.query(Player).filter(Player.id.in_(all_pids)).all()} if all_pids else {}

    teams_out = []
    global_seen: dict[int, int] = {}
    for t in sorted(s.teams, key=lambda x: x.id):
        for sm in t.squad_members:
            global_seen[sm.player_id] = global_seen.get(sm.player_id, 0) + 1

    for t in sorted(s.teams, key=lambda x: x.id):
        os_count = 0
        wk_count = 0
        spent = 0.0
        members = []
        for sm in t.squad_members:
            p = pmap.get(sm.player_id)
            if not p:
                continue
            if p.is_overseas:
                os_count += 1
            if sm.is_wicketkeeper_override or p.is_wicketkeeper:
                wk_count += 1
            if sm.price_crore:
                spent += float(sm.price_crore)
            members.append({
                "squad_member_id": sm.id,
                "player_id": p.id,
                "official_name": p.official_name,
                "primary_role": p.primary_role,
                "batting_band": p.batting_band,
                "nationality": p.nationality,
                "is_overseas": p.is_overseas,
                "is_capped": p.is_capped,
                "is_wicketkeeper": bool(sm.is_wicketkeeper_override if sm.is_wicketkeeper_override is not None else p.is_wicketkeeper),
                "is_captain": sm.is_captain,
                "is_available": sm.is_available,
                "price_crore": sm.price_crore,
                "acquisition_type": sm.acquisition_type,
                "overall_rating": round(p.overall_rating, 2) if p.overall_rating is not None else None,
                "data_confidence": p.data_confidence,
                "is_cross_team_duplicate": global_seen.get(p.id, 0) > 1,
            })
        members.sort(key=lambda m: -(m["overall_rating"] or 0))
        rules = s.rules or {}
        os_sq_limit = int(rules.get("overseas_squad_limit", 8))
        warnings = []
        if len(members) < 11:
            warnings.append(f"Needs at least 11 players ({len(members)} added)")
        if os_count > os_sq_limit:
            warnings.append(f"Exceeds overseas squad limit ({os_count}/{os_sq_limit})")
        if wk_count == 0 and len(members) >= 1:
            warnings.append("No wicketkeeper assigned yet")
        if spent > t.purse_crore:
            warnings.append(f"Over purse (₹{spent:.2f} Cr / ₹{t.purse_crore:.0f} Cr)")

        teams_out.append({
            "id": t.id,
            "name": t.name,
            "short_code": t.short_code,
            "primary_color": t.primary_color,
            "secondary_color": t.secondary_color,
            "logo_emoji": t.logo_emoji,
            "purse_crore": t.purse_crore,
            "spent_crore": round(spent, 2),
            "remaining_crore": round(t.purse_crore - spent, 2),
            "is_submitted": t.is_submitted,
            "squad_count": len(members),
            "overseas_count": os_count,
            "wicketkeeper_count": wk_count,
            "warnings": warnings,
            "members": members,
        })

    latest_snap = max(s.snapshots, key=lambda x: x.id) if s.snapshots else None
    return {
        "id": s.id,
        "name": s.name,
        "description": s.description,
        "season_label": s.season_label,
        "status": s.status,
        "is_sample_demo": s.is_sample_demo,
        "rules": s.rules or {},
        "methodology_version": s.methodology_version,
        "statistical_cutoff_date": str(s.statistical_cutoff_date) if s.statistical_cutoff_date else None,
        "finalized_at": s.finalized_at.isoformat() if s.finalized_at else None,
        "latest_snapshot_id": latest_snap.id if latest_snap else None,
        "teams": teams_out,
    }


@router.get("")
def list_sessions(db: Session = Depends(get_db)):
    rows = db.query(AuctionSession).order_by(AuctionSession.updated_at.desc()).all()
    out = []
    for s in rows:
        snap = max(s.snapshots, key=lambda x: x.id) if s.snapshots else None
        out.append({
            "id": s.id,
            "name": s.name,
            "season_label": s.season_label,
            "status": s.status,
            "is_sample_demo": s.is_sample_demo,
            "team_count": len(s.teams),
            "latest_snapshot_id": snap.id if snap else None,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        })
    return {"items": out}


@router.post("")
def create_session(req: CreateSessionReq, db: Session = Depends(get_db)):
    settings = get_settings()
    default_rules = {
        "overseas_xi_limit": settings.default_overseas_xi_limit,
        "overseas_squad_limit": settings.default_overseas_squad_limit,
        "min_squad_size": settings.default_min_squad_size,
        "max_squad_size": settings.default_max_squad_size,
        "min_bowling_options": settings.default_min_bowling_options,
        "require_wicketkeeper": True,
        "purse_crore": settings.default_purse_crore,
    }
    if req.rules:
        default_rules.update(req.rules)
    sess = AuctionSession(
        name=req.name.strip(),
        description=req.description,
        season_label=req.season_label,
        rules=default_rules,
        methodology_version=settings.default_methodology_version,
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    cache.invalidate_prefix("overview:")
    return _serialize_session(sess, db)


@router.get("/{session_id}")
def get_session(session_id: int, db: Session = Depends(get_db)):
    sess = db.get(AuctionSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Auction session not found")
    return _serialize_session(sess, db)


@router.delete("/{session_id}")
def delete_session(session_id: int, db: Session = Depends(get_db)):
    sess = db.get(AuctionSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Auction session not found")
    db.delete(sess)
    db.commit()
    cache.invalidate_prefix("overview:")
    return {"deleted": True, "session_id": session_id}


@router.post("/{session_id}/teams")
def add_team(session_id: int, req: CreateTeamReq, db: Session = Depends(get_db)):
    sess = db.get(AuctionSession, session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Auction session not found")
    code = req.short_code.upper().strip()
    if any(t.short_code == code for t in sess.teams):
        raise HTTPException(status_code=409, detail=f"Team code '{code}' already exists in this session")
    t = Team(
        session_id=sess.id,
        name=req.name.strip(),
        short_code=code,
        primary_color=req.primary_color,
        secondary_color=req.secondary_color,
        logo_emoji=req.logo_emoji,
        purse_crore=req.purse_crore,
        submission_order=len(sess.teams) + 1,
    )
    db.add(t)
    db.commit()
    db.refresh(sess)
    return _serialize_session(sess, db)


@router.delete("/{session_id}/teams/{team_id}")
def delete_team(session_id: int, team_id: int, db: Session = Depends(get_db)):
    t = db.query(Team).filter(Team.id == team_id, Team.session_id == session_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Team not found")
    db.delete(t)
    db.commit()
    return {"deleted": True, "team_id": team_id}


@router.post("/{session_id}/teams/{team_id}/players")
def add_player_to_team(session_id: int, team_id: int, req: AddPlayerReq, db: Session = Depends(get_db)):
    t = db.query(Team).filter(Team.id == team_id, Team.session_id == session_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Team not found")
    p = db.get(Player, req.player_id)
    if not p:
        raise HTTPException(status_code=404, detail="Player not found")
    existing = db.query(SquadMember).filter(SquadMember.team_id == team_id, SquadMember.player_id == req.player_id).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"{p.official_name} is already in {t.name}")
    sm = SquadMember(
        team_id=team_id,
        player_id=req.player_id,
        price_crore=req.price_crore,
        acquisition_type=req.acquisition_type,
        is_captain=req.is_captain,
        is_available=req.is_available,
    )
    db.add(sm)
    db.commit()
    sess = db.get(AuctionSession, session_id)
    return _serialize_session(sess, db)


@router.patch("/{session_id}/teams/{team_id}/players/{squad_member_id}")
def update_squad_member(
    session_id: int,
    team_id: int,
    squad_member_id: int,
    req: UpdateSquadMemberReq,
    db: Session = Depends(get_db),
):
    sm = (
        db.query(SquadMember)
        .join(Team, Team.id == SquadMember.team_id)
        .filter(SquadMember.id == squad_member_id, Team.id == team_id, Team.session_id == session_id)
        .first()
    )
    if not sm:
        raise HTTPException(status_code=404, detail="Squad member not found")
    if req.price_crore is not None:
        sm.price_crore = req.price_crore
    if req.is_captain is not None:
        if req.is_captain:
            db.query(SquadMember).filter(SquadMember.team_id == team_id).update({"is_captain": False})
        sm.is_captain = req.is_captain
    if req.is_wicketkeeper_override is not None:
        sm.is_wicketkeeper_override = req.is_wicketkeeper_override
    if req.is_available is not None:
        sm.is_available = req.is_available
    db.commit()
    sess = db.get(AuctionSession, session_id)
    return _serialize_session(sess, db)


@router.delete("/{session_id}/teams/{team_id}/players/{squad_member_id}")
def remove_player_from_team(session_id: int, team_id: int, squad_member_id: int, db: Session = Depends(get_db)):
    sm = (
        db.query(SquadMember)
        .join(Team, Team.id == SquadMember.team_id)
        .filter(SquadMember.id == squad_member_id, Team.id == team_id, Team.session_id == session_id)
        .first()
    )
    if not sm:
        raise HTTPException(status_code=404, detail="Squad member not found")
    db.delete(sm)
    db.commit()
    sess = db.get(AuctionSession, session_id)
    return _serialize_session(sess, db)


@router.post("/{session_id}/teams/{team_id}/import")
async def import_squad(
    session_id: int,
    team_id: int,
    file: Optional[UploadFile] = File(None),
    raw_text: str = Form(""),
    commit_matches: bool = Form(True),
    db: Session = Depends(get_db),
):
    t = db.query(Team).filter(Team.id == team_id, Team.session_id == session_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Team not found")

    content_bytes = b""
    filename = ""
    if file is not None:
        max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
        content_bytes = await file.read(max_bytes + 1)
        if len(content_bytes) > max_bytes:
            raise HTTPException(status_code=413, detail="Uploaded file exceeds max size limit")
        filename = file.filename or ""

    parsed = parse_squad_import(db, content_bytes, filename=filename, raw_text=raw_text)
    added_count = 0
    if commit_matches and parsed["matched"]:
        existing_pids = {sm.player_id for sm in t.squad_members}
        for m in parsed["matched"]:
            if m["player_id"] in existing_pids:
                continue
            db.add(SquadMember(
                team_id=t.id,
                player_id=m["player_id"],
                price_crore=m.get("price_crore"),
                acquisition_type="import",
            ))
            existing_pids.add(m["player_id"])
            added_count += 1
        db.commit()

    return {**parsed, "added_count": added_count}


@router.post("/{session_id}/finalize")
def finalize_auction(session_id: int, req: FinalizeReq = FinalizeReq(), db: Session = Depends(get_db)):
    try:
        snap = finalize_and_evaluate_session(
            db, session_id=session_id, iterations=req.iterations, evaluation_mode=req.evaluation_mode
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    cache.invalidate_prefix("overview:")
    return {
        "snapshot_id": snap.id,
        "session_id": snap.session_id,
        "methodology_version": snap.methodology_version,
        "winner_team_id": snap.winner_team_id,
        "close_margin_triggered": snap.close_margin_triggered,
        "verification_status": snap.verification_report.get("overall_status"),
    }


@router.get("/{session_id}/audit-log")
def get_audit_log(session_id: int, db: Session = Depends(get_db)):
    rows = (
        db.query(EvaluationAuditLog)
        .filter(EvaluationAuditLog.session_id == session_id)
        .order_by(EvaluationAuditLog.id.desc())
        .limit(50)
        .all()
    )
    return {
        "items": [
            {"id": r.id, "action": r.action, "actor": r.actor, "details": r.details, "created_at": r.created_at.isoformat()}
            for r in rows
        ]
    }
