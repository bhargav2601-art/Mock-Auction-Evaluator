from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import EvaluationSnapshot
from app.services.import_export import export_evaluation_csv, export_evaluation_pdf
from app.services.simulator import simulate_tournament, simulate_tournament_v2

router = APIRouter(prefix="/api/evaluations", tags=["Evaluations, XI & Simulator"])


class ResimulateReq(BaseModel):
    iterations: int = Field(10000, ge=200, le=25000)
    matches_per_pair: int = Field(2, ge=1, le=2)
    rating_spread: float = Field(16.67, ge=4.0, le=30.0)
    match_variance: float = Field(1.0, ge=0.4, le=2.5)
    toss_advantage: float = Field(0.02, ge=0.0, le=0.10)
    venue_bias: str = Field("neutral", pattern="^(neutral|batting_friendly|spin_friendly|pace_friendly)$")
    seed: int = 42


def _serialize_snapshot(snap: EvaluationSnapshot) -> dict:
    teams = sorted(snap.team_evaluations, key=lambda x: x.rank)
    return {
        "id": snap.id,
        "session_id": snap.session_id,
        "session_name": snap.session.name if snap.session else None,
        "is_sample_demo": snap.session.is_sample_demo if snap.session else False,
        "methodology_version": snap.methodology_version,
        "data_version": snap.data_version,
        "model_version": snap.model_version,
        "statistical_cutoff_date": str(snap.statistical_cutoff_date) if snap.statistical_cutoff_date else None,
        "frozen_rules": snap.frozen_rules,
        "frozen_squad_hash": snap.frozen_squad_hash,
        "winner_team_id": snap.winner_team_id,
        "runner_up_team_id": snap.runner_up_team_id,
        "close_margin_triggered": snap.close_margin_triggered,
        "tie_breaker_used": snap.tie_breaker_used,
        "verification_report": snap.verification_report,
        "simulation_results": snap.simulation_results,
        "pitch_rankings": snap.pitch_rankings,
        "ai_summary": snap.ai_summary,
        "created_at": snap.created_at.isoformat() if snap.created_at else None,
        "teams": [
            {
                "team_id": t.team_id,
                "team_name": t.team_name,
                "team_code": t.team_code,
                "rank": t.rank,
                "total_score": round(t.total_score, 4),
                "confidence_score": t.confidence_score,
                "is_legal_xi": t.is_legal_xi,
                "category_scores": t.category_scores,
                "playing_xis": t.playing_xis,
                "pitch_ratings": t.pitch_ratings,
                "tactical_summary": t.tactical_summary,
                "frozen_squad_players": t.frozen_squad_players,
            }
            for t in teams
        ],
    }


@router.get("/latest")
def get_latest_evaluation(db: Session = Depends(get_db)):
    snap = db.query(EvaluationSnapshot).order_by(EvaluationSnapshot.id.desc()).first()
    if not snap:
        raise HTTPException(status_code=404, detail="No evaluations have been generated yet.")
    return _serialize_snapshot(snap)


@router.get("/{snapshot_id}")
def get_evaluation(snapshot_id: int, db: Session = Depends(get_db)):
    snap = db.get(EvaluationSnapshot, snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Evaluation snapshot not found")
    return _serialize_snapshot(snap)


@router.post("/{snapshot_id}/simulate")
def rerun_simulation(snapshot_id: int, req: ResimulateReq, db: Session = Depends(get_db)):
    snap = db.get(EvaluationSnapshot, snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Evaluation snapshot not found")
    # Default to all evaluable teams (matching all_teams mode); only exclude non-compliant teams when snapshot is strict_ipl
    strict_mode = (snap.frozen_rules or {}).get("evaluation_mode") == "strict_ipl"
    if strict_mode:
        sim_candidates = [t for t in snap.team_evaluations if t.is_legal_xi]
    else:
        sim_candidates = [
            t for t in snap.team_evaluations
            if t.total_score > 0 and (t.tactical_summary or {}).get("compliance_status") != "insufficient_data"
        ]
    if len(sim_candidates) < 2:
        raise HTTPException(status_code=400, detail="At least 2 evaluable squads are required to run tournament simulation.")
    use_v2 = snap.methodology_version == "IPL-SI-v2.0"
    if use_v2:
        return simulate_tournament_v2(
            [
                {
                    "team_id": t.team_id,
                    "team_name": t.team_name,
                    "team_code": t.team_code,
                    "score": t.total_score,
                    "confidence_score": t.confidence_score,
                    "category_scores": t.category_scores,
                    "is_legal_xi": t.is_legal_xi,
                    "compliance_status": (t.tactical_summary or {}).get("compliance_status", "strict_legal"),
                }
                for t in sim_candidates
            ],
            iterations=req.iterations,
            matches_per_pair=req.matches_per_pair,
            rating_spread=req.rating_spread,
            match_variance=req.match_variance,
            toss_advantage=req.toss_advantage,
            venue_bias=req.venue_bias,
            seed=req.seed,
        )
    res = simulate_tournament(
        [
            {
                "team_id": t.team_id,
                "team_name": t.team_name,
                "team_code": t.team_code,
                "score": t.total_score,
                "is_legal_xi": t.is_legal_xi,
                "compliance_status": (t.tactical_summary or {}).get("compliance_status", "strict_legal"),
            }
            for t in sim_candidates
        ],
        iterations=req.iterations,
        matches_per_pair=req.matches_per_pair,
        rating_spread=req.rating_spread,
        match_variance=req.match_variance,
        toss_advantage=req.toss_advantage,
        seed=req.seed,
    )
    return res


@router.get("/{snapshot_id}/export/csv")
def export_csv(snapshot_id: int, db: Session = Depends(get_db)):
    snap = db.get(EvaluationSnapshot, snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Evaluation snapshot not found")
    data = export_evaluation_csv(snap)
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="ipl-evaluation-{snapshot_id}.csv"'},
    )


@router.get("/{snapshot_id}/export/pdf")
def export_pdf(snapshot_id: int, db: Session = Depends(get_db)):
    snap = db.get(EvaluationSnapshot, snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Evaluation snapshot not found")
    data = export_evaluation_pdf(snap)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="ipl-evaluation-{snapshot_id}.pdf"'},
    )
