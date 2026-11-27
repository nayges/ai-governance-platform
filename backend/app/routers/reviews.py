from datetime import date

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import Review
from ..schemas import DecisionIn, ReviewIn, ReviewOut
from ..security import current_actor
from ..services import governance as g, idempotency
from ..services.governance import Actor
from .deps import today

router = APIRouter(prefix="/api", tags=["reviews"])


def _out(session: Session, r: Review, day: date) -> dict:
    d = ReviewOut.model_validate(r).model_dump()
    d["system"] = {"id": r.system.id, "ref": r.system.ref, "name": r.system.name, "risk_tier": r.system.risk_tier,
                   "owner_id": r.system.owner_id}
    d["overdue"] = r.status == "requested" and r.due_date < day
    if r.status == "requested":
        d["gates"] = g.approval_gates(session, r.system, day)
    return d


@router.get("/reviews", summary="Review queue (open first) with live approval gates")
def queue(status: str | None = Query(None, pattern="^(requested|approved|rejected|changes_requested)$"),
          session: Session = Depends(get_session), _: Actor = Depends(current_actor), day: date = Depends(today)):
    stmt = select(Review).order_by(Review.status != "requested", Review.due_date)
    if status:
        stmt = stmt.where(Review.status == status)
    return [_out(session, r, day) for r in session.scalars(stmt.limit(500))]


@router.post("/reviews", status_code=201, summary="Request a review (owner of the system or admin)")
def request(body: ReviewIn, idempotency_key: str | None = Header(default=None), session: Session = Depends(get_session),
            settings: Settings = Depends(get_settings), actor: Actor = Depends(current_actor), day: date = Depends(today)):
    system = g.get_system(session, body.system_id)
    return idempotency.run(session, actor.id, idempotency_key, "POST /reviews", body.model_dump(),
                           lambda: _out(session, g.request_review(session, actor, system, body.kind, settings, day), day))


def _get(session: Session, review_id: str) -> Review:
    r = session.get(Review, review_id)
    if r is None:
        raise g.GovernanceError(404, "Review not found")
    return r


@router.get("/reviews/{review_id}")
def get_review(review_id: str, session: Session = Depends(get_session), _: Actor = Depends(current_actor),
               day: date = Depends(today)):
    return _out(session, _get(session, review_id), day)


@router.post("/reviews/{review_id}/approve",
             summary="Reviewer approves (separation of duties + all gates: assessment, controls, evidence, incidents, risks)")
def approve(review_id: str, body: DecisionIn, session: Session = Depends(get_session),
            settings: Settings = Depends(get_settings), actor: Actor = Depends(current_actor), day: date = Depends(today)):
    r = g.approve_review(session, actor, _get(session, review_id), body.note, settings, day)
    session.commit()
    return _out(session, r, day)


@router.post("/reviews/{review_id}/reject", summary="Reviewer rejects with a note")
def reject(review_id: str, body: DecisionIn, session: Session = Depends(get_session), actor: Actor = Depends(current_actor),
           day: date = Depends(today)):
    r = g.decide_negative(session, actor, _get(session, review_id), "rejected", body.note or "", day)
    session.commit()
    return _out(session, r, day)


@router.post("/reviews/{review_id}/request-changes", summary="Reviewer sends the review back with required changes")
def request_changes(review_id: str, body: DecisionIn, session: Session = Depends(get_session),
                    actor: Actor = Depends(current_actor), day: date = Depends(today)):
    r = g.decide_negative(session, actor, _get(session, review_id), "changes_requested", body.note or "", day)
    session.commit()
    return _out(session, r, day)
