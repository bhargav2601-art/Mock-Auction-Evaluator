import uuid
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ResearchJob
from app.services.whatsapp_evaluator import (
    build_comprehensive_results_payload,
    export_results_xlsx,
    run_whatsapp_evaluation_job,
)
from app.services.whatsapp_parser import parse_whatsapp_chat

router = APIRouter(prefix="/api/whatsapp", tags=["WhatsApp Squad Import & Evaluation"])


class WhatsAppParseReq(BaseModel):
    raw_chat: str = Field(..., min_length=5, max_length=150000)


class VerifiedPlayerItem(BaseModel):
    player_id: int
    batting_order: Optional[int] = None
    is_impact: bool = False
    impact_role: Optional[str] = None
    is_captain: bool = False
    is_wicketkeeper: bool = False


class VerifiedTeamItem(BaseModel):
    owner_name: str
    team_name: str
    short_code: str
    players: list[VerifiedPlayerItem]


class WhatsAppAnalyseReq(BaseModel):
    auction_name: str = Field("WhatsApp Mock Auction", min_length=2, max_length=180)
    teams: list[VerifiedTeamItem] = Field(..., min_length=1)
    rules: Optional[dict[str, Any]] = None
    iterations: int = Field(10000, ge=200, le=25000)
    evaluation_mode: str = Field("all_teams", pattern="^(all_teams|strict_ipl)$")
    methodology_version: str = Field("IPL-SI-v2.0", pattern=r"^(IPL-SI-v1\.0|IPL-SI-v2\.0)$")
    xi_mode: str = Field("optimized", pattern="^(optimized|submitted)$")


@router.post("/parse")
def parse_whatsapp_endpoint(req: WhatsAppParseReq, db: Session = Depends(get_db)):
    return parse_whatsapp_chat(db, req.raw_chat)


@router.post("/analyse")
def analyse_whatsapp_teams(
    req: WhatsAppAnalyseReq,
    bg: BackgroundTasks,
    db: Session = Depends(get_db),
):
    if not any(len(t.players) >= 1 for t in req.teams):
        raise HTTPException(status_code=400, detail="Add at least one verified player before analysing.")

    job_id = f"wa-{uuid.uuid4().hex[:10]}"
    job = ResearchJob(
        id=job_id,
        job_type="whatsapp_evaluate",
        status="queued",
        progress=0.0,
        message="Queued for verified player research and comparative evaluation…",
        result_summary={"processed_players": 0, "total_unique_players": 0, "completed_source_checks": 0},
    )
    db.add(job)
    db.commit()

    payload = [t.model_dump() for t in req.teams]
    bg.add_task(
        run_whatsapp_evaluation_job,
        job_id,
        req.auction_name,
        payload,
        req.rules,
        req.iterations,
        req.evaluation_mode,
        req.methodology_version,
        req.xi_mode,
    )
    return {"job_id": job_id, "status": "queued"}


@router.get("/jobs/{job_id}")
def get_whatsapp_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(ResearchJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "id": job.id,
        "status": job.status,
        "progress": job.progress,
        "message": job.message,
        "result_summary": job.result_summary or {},
        "error": job.error,
    }


@router.get("/results/{snapshot_id}")
def get_whatsapp_results(snapshot_id: int, db: Session = Depends(get_db)):
    try:
        return build_comprehensive_results_payload(db, snapshot_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/results/{snapshot_id}/export/xlsx")
def export_whatsapp_xlsx(snapshot_id: int, db: Session = Depends(get_db)):
    try:
        data = export_results_xlsx(db, snapshot_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="ipl-whatsapp-evaluation-{snapshot_id}.xlsx"'},
    )


@router.get("/results/{snapshot_id}/export/whatsapp-text")
def export_whatsapp_text(snapshot_id: int, db: Session = Depends(get_db)):
    try:
        payload = build_comprehensive_results_payload(db, snapshot_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Response(content=payload["whatsapp_share_text"].encode("utf-8"), media_type="text/plain; charset=utf-8")
