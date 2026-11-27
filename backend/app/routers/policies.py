from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..security import current_actor
from ..services import governance as g, policies
from ..services.governance import Actor
from .deps import today

router = APIRouter(prefix="/api", tags=["policies"])


@router.get("/policies", summary="Policy templates (not legal advice)")
def list_policies(_: Actor = Depends(current_actor)):
    return policies.list_templates()


@router.get("/policies/{key}/render", summary="Render a policy template for one system (Markdown; nothing is published)")
def render(key: str, system_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
           _: Actor = Depends(current_actor), day: date = Depends(today)):
    return policies.render(session, settings, key, g.get_system(session, system_id), day)
