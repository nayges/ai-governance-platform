from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import User
from ..schemas import UserOut
from ..security import current_actor
from ..services import catalog, governance as g, seed
from ..services.governance import Actor
from .deps import roles, today

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/meta", summary="Mode, auth options, personas (demo) and disclaimers shown in the UI")
def meta(settings: Settings = Depends(get_settings), session: Session = Depends(get_session)):
    personas = []
    if settings.app_mode == "demo":
        personas = [UserOut.model_validate(u).model_dump() for u in session.scalars(select(User).order_by(User.id))]
    return {"app_name": settings.app_name, "mode": settings.app_mode, "oidc_enabled": settings.oidc_enabled,
            "personas": personas, "questionnaire_version": catalog.questionnaire()["version"],
            "external_notifications": "none (reminders are in-app only)",
            "audit_export_signed": bool(settings.audit_export_signing_key),
            "disclaimer": ("Internal governance workflow tool. Risk tiers are an internal triage aid, not a legal "
                           "classification. Nothing here certifies compliance with any law or standard."),
            "data_notice": "Demo data is synthetic and describes a fictional organisation." if settings.app_mode == "demo" else None}


@router.get("/me", response_model=UserOut)
def me(actor: Actor = Depends(current_actor), session: Session = Depends(get_session)):
    return session.get(User, actor.id)


@router.get("/users", response_model=list[UserOut])
def users(_: Actor = Depends(current_actor), session: Session = Depends(get_session)):
    return session.scalars(select(User).where(User.active.is_(True)).order_by(User.name)).all()


@router.post("/demo/seed", summary="Demo mode only: load the FICTIONAL 15-system scenario through the service layer")
def demo_seed(settings: Settings = Depends(get_settings), session: Session = Depends(get_session),
              _: Actor = Depends(roles("admin"))):
    if settings.app_mode != "demo":
        raise g.GovernanceError(403, "Seeding is only available in demo mode")
    return seed.seed_demo(session, settings)


@router.get("/dashboard", summary="Portfolio metrics with method, numerator, denominator and sample size")
def dashboard(settings: Settings = Depends(get_settings), session: Session = Depends(get_session),
              _: Actor = Depends(current_actor), day: date = Depends(today)):
    return g.portfolio_metrics(session, settings, day)


@router.get("/reminders", summary="Periodic reviews due soon or overdue, and open reviews past their due date")
def list_reminders(settings: Settings = Depends(get_settings), session: Session = Depends(get_session),
                   _: Actor = Depends(current_actor), day: date = Depends(today)):
    return {"as_of": day, "window_days": settings.reminder_window_days, "items": g.reminders(session, settings, day)}


@router.post("/reminders/run", summary="Open periodic review requests for due systems (in-app only; nothing is sent)")
def run_reminders(settings: Settings = Depends(get_settings), session: Session = Depends(get_session),
                  actor: Actor = Depends(current_actor), day: date = Depends(today)):
    out = g.run_reminders(session, actor, settings, day)
    session.commit()
    return out
