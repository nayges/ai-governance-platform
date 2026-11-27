from datetime import date

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Control, Evidence, SystemControl
from ..schemas import ControlOut, ControlUpdateIn, EvidenceDecisionIn, EvidenceIn, EvidenceOut
from ..security import current_actor
from ..services import governance as g, idempotency
from ..services.governance import Actor
from .deps import today

router = APIRouter(prefix="/api", tags=["controls & evidence"])


@router.get("/controls", response_model=list[ControlOut], summary="Control catalog (framework references are informative only)")
def catalog(session: Session = Depends(get_session), _: Actor = Depends(current_actor)):
    return session.scalars(select(Control).order_by(Control.id)).all()


@router.patch("/system-controls/{sc_id}", summary="Set a mapped control to planned / implemented / not_applicable (justified)")
def update_control(sc_id: str, body: ControlUpdateIn, session: Session = Depends(get_session),
                   actor: Actor = Depends(current_actor)):
    sc = session.get(SystemControl, sc_id)
    if sc is None:
        raise g.GovernanceError(404, "Mapped control not found")
    g.update_control(session, actor, sc, body.status, body.justification)
    session.commit()
    return {"id": sc.id, "control_id": sc.control_id, "status": sc.status, "justification": sc.justification}


@router.get("/evidence", response_model=list[EvidenceOut], summary="Evidence register (filter by status)")
def register(status: str | None = None, session: Session = Depends(get_session), _: Actor = Depends(current_actor)):
    stmt = select(Evidence).order_by(Evidence.created_at.desc())
    if status:
        stmt = stmt.where(Evidence.status == status)
    return session.scalars(stmt.limit(500)).all()


@router.post("/evidence", status_code=201, response_model=EvidenceOut,
             summary="Register evidence for a mapped control (reference + optional SHA-256; Idempotency-Key supported)")
def submit(body: EvidenceIn, idempotency_key: str | None = Header(default=None), session: Session = Depends(get_session),
           actor: Actor = Depends(current_actor), day: date = Depends(today)):
    sc = session.get(SystemControl, body.system_control_id)
    if sc is None:
        raise g.GovernanceError(404, "Mapped control not found")
    return idempotency.run(session, actor.id, idempotency_key, "POST /evidence", body.model_dump(),
                           lambda: EvidenceOut.model_validate(g.submit_evidence(session, actor, sc, body.model_dump(), day)))


def _decide(evidence_id: str, accept: bool, body: EvidenceDecisionIn, session: Session, actor: Actor, day: date):
    e = session.get(Evidence, evidence_id)
    if e is None:
        raise g.GovernanceError(404, "Evidence not found")
    g.review_evidence(session, actor, e, accept, body.note, day)
    session.commit()
    return e


@router.post("/evidence/{evidence_id}/accept", response_model=EvidenceOut, summary="Reviewer accepts evidence (four-eyes)")
def accept(evidence_id: str, body: EvidenceDecisionIn, session: Session = Depends(get_session),
           actor: Actor = Depends(current_actor), day: date = Depends(today)):
    return _decide(evidence_id, True, body, session, actor, day)


@router.post("/evidence/{evidence_id}/reject", response_model=EvidenceOut, summary="Reviewer rejects evidence with a note")
def reject(evidence_id: str, body: EvidenceDecisionIn, session: Session = Depends(get_session),
           actor: Actor = Depends(current_actor), day: date = Depends(today)):
    return _decide(evidence_id, False, body, session, actor, day)
