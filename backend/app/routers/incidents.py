from datetime import date

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import Incident
from ..schemas import IncidentIn, IncidentOut, IncidentStatusIn
from ..security import current_actor
from ..services import governance as g, idempotency
from ..services.governance import Actor
from .deps import today

router = APIRouter(prefix="/api", tags=["incidents"])


def _out(i: Incident) -> dict:
    d = IncidentOut.model_validate(i).model_dump()
    d["system"] = {"id": i.system.id, "ref": i.system.ref, "name": i.system.name}
    return d


@router.get("/incidents")
def list_incidents(status: str | None = Query(None, pattern="^(open|investigating|resolved)$"),
                   session: Session = Depends(get_session), _: Actor = Depends(current_actor)):
    stmt = select(Incident).order_by(Incident.status == "resolved", Incident.occurred_at.desc())
    if status:
        stmt = stmt.where(Incident.status == status)
    return [_out(i) for i in session.scalars(stmt.limit(500))]


@router.post("/incidents", status_code=201,
             summary="Report an AI incident (high/critical opens an incident review; Idempotency-Key supported)")
def report(body: IncidentIn, idempotency_key: str | None = Header(default=None), session: Session = Depends(get_session),
           settings: Settings = Depends(get_settings), actor: Actor = Depends(current_actor), day: date = Depends(today)):
    system = g.get_system(session, body.system_id)
    return idempotency.run(session, actor.id, idempotency_key, "POST /incidents", body.model_dump(),
                           lambda: _out(g.report_incident(session, actor, system, body.model_dump(), settings, day)))


@router.post("/incidents/{incident_id}/status", summary="Move an incident to investigating or resolved (resolution required)")
def update(incident_id: str, body: IncidentStatusIn, session: Session = Depends(get_session),
           actor: Actor = Depends(current_actor), day: date = Depends(today)):
    i = session.get(Incident, incident_id)
    if i is None:
        raise g.GovernanceError(404, "Incident not found")
    g.update_incident(session, actor, i, body.status, body.resolution, day)
    session.commit()
    return _out(i)
