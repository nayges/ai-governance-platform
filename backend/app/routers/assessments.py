from datetime import date

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import Assessment
from ..schemas import AssessmentIn, AssessmentOut, ScorePreviewIn
from ..security import current_actor
from ..services import catalog, governance as g, idempotency, scoring
from ..services.governance import Actor
from .deps import today

router = APIRouter(prefix="/api", tags=["assessments"])


@router.get("/questionnaire", summary="Current risk questionnaire with points per option and tier thresholds")
def questionnaire(_: Actor = Depends(current_actor)):
    return catalog.questionnaire()


@router.get("/risk-catalog", summary="Risk templates and the answers that trigger them")
def risk_catalog(_: Actor = Depends(current_actor)):
    return catalog.load("risk_catalog.json")


@router.post("/assessments/preview", summary="Score answers without saving (transparent breakdown)")
def preview(body: ScorePreviewIn, _: Actor = Depends(current_actor)):
    try:
        result = scoring.score(body.answers)
    except scoring.ScoringError as exc:
        raise g.GovernanceError(422, str(exc)) from exc
    result["triggered_risks"] = [{"key": t["key"], "title": t["title"], "triggered_by": t["triggered_by"]}
                                 for t in scoring.triggered_risks(body.answers)]
    return result


@router.post("/assessments", status_code=201, response_model=AssessmentOut,
             summary="Save a draft or submit a risk assessment (submit recomputes tier, risks and control mapping)")
def save(body: AssessmentIn, idempotency_key: str | None = Header(default=None), session: Session = Depends(get_session),
         settings: Settings = Depends(get_settings), actor: Actor = Depends(current_actor), day: date = Depends(today)):
    system = g.get_system(session, body.system_id)
    return idempotency.run(session, actor.id, idempotency_key, "POST /assessments", body.model_dump(), lambda: (
        AssessmentOut.model_validate(g.save_assessment(session, actor, system, body.answers, body.submit, settings, day))))


@router.get("/assessments/{assessment_id}", response_model=AssessmentOut)
def get_assessment(assessment_id: str, session: Session = Depends(get_session), _: Actor = Depends(current_actor)):
    a = session.get(Assessment, assessment_id)
    if a is None:
        raise g.GovernanceError(404, "Assessment not found")
    return a


@router.get("/systems/{system_id}/assessments", response_model=list[AssessmentOut])
def history(system_id: str, session: Session = Depends(get_session), _: Actor = Depends(current_actor)):
    s = g.get_system(session, system_id)
    return session.scalars(select(Assessment).where(Assessment.system_id == s.id).order_by(Assessment.created_at.desc())).all()
