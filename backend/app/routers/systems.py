from datetime import date

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import AISystem, Assessment, Incident, Review, Risk
from ..schemas import (AssessmentOut, ControlOut, EvidenceOut, IncidentOut, ReviewOut, RiskAcceptIn, RiskOut,
                       SystemCreate, SystemOut, SystemUpdate)
from ..security import current_actor
from ..services import governance as g, idempotency
from ..services.governance import Actor
from .deps import today

router = APIRouter(prefix="/api", tags=["inventory"])


@router.get("/systems", response_model=list[SystemOut], summary="AI system inventory with filters")
def list_systems(tier: str | None = Query(None, pattern="^(low|medium|high|unacceptable|unassessed)$"),
                 approval_status: str | None = Query(None, max_length=20), owner_id: str | None = Query(None, max_length=40),
                 q: str | None = Query(None, max_length=80), session: Session = Depends(get_session),
                 _: Actor = Depends(current_actor)):
    stmt = select(AISystem).order_by(AISystem.ref)
    if tier == "unassessed":
        stmt = stmt.where(AISystem.risk_tier.is_(None))
    elif tier:
        stmt = stmt.where(AISystem.risk_tier == tier)
    if approval_status:
        stmt = stmt.where(AISystem.approval_status == approval_status)
    if owner_id:
        stmt = stmt.where(AISystem.owner_id == owner_id)
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        stmt = stmt.where(or_(AISystem.name.ilike(like), AISystem.ref.ilike(like), AISystem.business_unit.ilike(like)))
    return session.scalars(stmt).all()


@router.post("/systems", status_code=201, response_model=SystemOut,
             summary="Register an AI system (owner or admin; Idempotency-Key supported)")
def create_system(body: SystemCreate, idempotency_key: str | None = Header(default=None),
                  session: Session = Depends(get_session), actor: Actor = Depends(current_actor)):
    return idempotency.run(session, actor.id, idempotency_key, "POST /systems", body.model_dump(),
                           lambda: SystemOut.model_validate(g.create_system(session, actor, body.model_dump())))


@router.patch("/systems/{system_id}", response_model=SystemOut)
def update_system(system_id: str, body: SystemUpdate, session: Session = Depends(get_session),
                  actor: Actor = Depends(current_actor)):
    s = g.update_system(session, actor, g.get_system(session, system_id), body.model_dump(exclude_unset=True))
    session.commit()
    return s


@router.get("/systems/{system_id}", summary="Everything about one system: metrics, assessment, risks, controls, evidence, reviews, incidents, gates")
def system_detail(system_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                  _: Actor = Depends(current_actor), day: date = Depends(today)):
    s = g.get_system(session, system_id)
    latest = g.latest_submitted(session, s.id)
    draft = session.scalar(select(Assessment).where(Assessment.system_id == s.id, Assessment.status == "draft"))
    controls = [{"id": r["sc"].id, "control": ControlOut.model_validate(r["control"]), "status": r["sc"].status,
                 "justification": r["sc"].justification, "reasons": r["sc"].reasons, "applicable": r["applicable"],
                 "required_types": r["required_types"], "satisfied_types": r["satisfied_types"],
                 "missing_types": r["missing_types"], "expired_types": r["expired_types"],
                 "evidence": [EvidenceOut.model_validate(e) for e in r["evidence"]]}
                for r in g.control_rows(session, s, day)]
    return {
        "system": SystemOut.model_validate(s), "metrics": g.system_metrics(session, s, day),
        "assessment": AssessmentOut.model_validate(latest) if latest else None,
        "draft": AssessmentOut.model_validate(draft) if draft else None,
        "risks": [RiskOut.model_validate(r) for r in session.scalars(
            select(Risk).where(Risk.system_id == s.id).order_by(Risk.residual_score.desc(), Risk.key))],
        "controls": controls,
        "reviews": [ReviewOut.model_validate(r) for r in session.scalars(
            select(Review).where(Review.system_id == s.id).order_by(Review.created_at.desc()))],
        "incidents": [IncidentOut.model_validate(i) for i in session.scalars(
            select(Incident).where(Incident.system_id == s.id).order_by(Incident.occurred_at.desc()))],
        "approval_gates": g.approval_gates(session, s, day),
        "review_cadence_days": settings.cadence_days(s.risk_tier),
    }


@router.post("/risks/{risk_id}/accept", response_model=RiskOut, summary="Reviewer accepts a residual risk with rationale")
def accept_risk(risk_id: str, body: RiskAcceptIn, session: Session = Depends(get_session),
                actor: Actor = Depends(current_actor)):
    r = session.get(Risk, risk_id)
    if r is None:
        raise g.GovernanceError(404, "Risk not found")
    g.accept_risk(session, actor, r, body.rationale)
    session.commit()
    return r

