"""Reference data (users, controls) and the FICTIONAL 15-system demo scenario.

The scenario is replayed through the normal service layer (permissions, separation of duties, gates and audit
chain all apply). Domain dates (assessed, approved, due) are backdated relative to the seed date; audit-event
timestamps are the real time the seed ran.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import AISystem, Control, Evidence, SystemControl, User
from . import catalog, governance as g

REVIEWERS = ("u-sofia", "u-tomas")


def ensure_reference_data(session: Session) -> dict:
    users = controls = 0
    for u in catalog.personas():
        if session.get(User, u["id"]) is None:
            session.add(User(id=u["id"], name=u["name"], email=u["email"], role=u["role"], title=u.get("title")))
            users += 1
    for c in catalog.controls():
        row = session.get(Control, c["id"])
        if row is None:
            session.add(Control(id=c["id"], title=c["title"], description=c["description"], category=c["category"],
                                required_for_tiers=c["required_for_tiers"], evidence_types=c["evidence_types"],
                                references=c["references"]))
            controls += 1
    session.commit()
    return {"users_added": users, "controls_added": controls}


def _actor(session: Session, uid: str) -> g.Actor:
    return g.actor_of(session.get(User, uid))


def _sc(session: Session, system: AISystem, cid: str) -> SystemControl | None:
    return session.scalar(select(SystemControl).where(SystemControl.system_id == system.id, SystemControl.control_id == cid))


def seed_demo(session: Session, settings: Settings, today: date | None = None) -> dict:
    ensure_reference_data(session)
    if session.scalar(select(func.count()).select_from(AISystem)):
        return {"created": False, "detail": "Systems already exist; demo seed skipped"}
    today = today or date.today()
    sc_data = catalog.scenario()
    admin = _actor(session, "u-avery")
    for i, spec in enumerate(sc_data["systems"]):
        owner = _actor(session, spec["owner"])
        reviewer = _actor(session, REVIEWERS[i % 2])
        system = g.create_system(session, owner, {k: spec.get(k) for k in (
            "ref", "name", "description", "purpose", "business_unit", "vendor", "model_type", "deployment_status")}
            | {"owner_id": spec["owner"]})
        if "draft_answers" in spec:
            g.save_assessment(session, owner, system, spec["draft_answers"], False, settings, today - timedelta(days=2))
        if "answers" not in spec:
            session.commit()
            continue
        d0 = today - timedelta(days=spec["assessed_days_ago"])
        g.save_assessment(session, owner, system, spec["answers"], True, settings, d0)
        rows = g.control_rows(session, system, d0)
        planned = set(spec.get("controls_planned", []))
        implemented_only = set(spec.get("controls_implemented", []))
        na = spec.get("control_not_applicable", {})
        for r in rows:
            cid = r["sc"].control_id
            if cid in na:
                g.update_control(session, owner, r["sc"], "not_applicable", na[cid])
            elif (spec["controls"] == "implemented" and cid not in planned) or cid in implemented_only:
                g.update_control(session, owner, r["sc"], "implemented", None)
        # evidence register
        mode = spec.get("evidence", "none")
        missing = set(spec.get("evidence_missing", []))
        present = set(spec.get("evidence_present", []))
        rejected = set(spec.get("evidence_rejected", []))
        expired = set(spec.get("evidence_expired", []))
        for r in g.control_rows(session, system, d0):
            cid = r["sc"].control_id
            if r["sc"].status == "not_applicable":
                continue
            wanted = (mode == "complete" and cid not in missing) or (mode == "partial" and (cid in present or cid in rejected))
            if not wanted:
                continue
            for etype in r["required_types"]:
                slug = f"{system.ref}-{cid}-{etype.replace(' ', '-')}".lower()
                valid_until = (today - timedelta(days=20)) if cid in expired else (d0 + timedelta(days=730))
                e = g.submit_evidence(session, owner, r["sc"], {
                    "evidence_type": etype, "title": f"{etype.capitalize()} — {system.name}",
                    "location": f"https://docs.lumenridge.example/governance/{slug}",
                    "sha256": hashlib.sha256(slug.encode()).hexdigest(), "valid_until": valid_until}, d0)
                if cid in rejected:
                    g.review_evidence(session, reviewer, e, False, "Document is a draft without version or sign-off; resubmit the approved version.", d0)
                else:
                    g.review_evidence(session, reviewer, e, True, None, d0)
        # reviews
        if "approved_days_ago" in spec:
            dr = today - timedelta(days=spec["approved_days_ago"])
            rv = g.request_review(session, owner, system, "initial", settings, dr - timedelta(days=5))
            g.approve_review(session, reviewer, rv, "Controls and evidence verified.", settings, dr)
        if "review_requested_days_ago" in spec:
            dq = today - timedelta(days=spec["review_requested_days_ago"])
            due = today + timedelta(days=spec["review_due_days"]) if "review_due_days" in spec else None
            g.request_review(session, owner, system, "initial", settings, dq, due_date=due)
        session.commit()
    for inc in sc_data["incidents"]:
        system = g.get_system(session, inc["system"])
        reporter = _actor(session, inc["reporter"])
        day = today - timedelta(days=inc["days_ago"])
        i = g.report_incident(session, reporter, system, {
            "ref": inc["ref"], "severity": inc["severity"], "title": inc["title"], "description": inc["description"],
            "occurred_at": datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=9)},
            settings, day)
        if inc["status"] in ("investigating", "resolved"):
            g.update_incident(session, reporter, i, "investigating", None, day)
        if inc["status"] == "resolved":
            g.update_incident(session, _actor(session, inc["resolver"]), i, "resolved", inc["resolution"],
                              today - timedelta(days=inc["resolved_days_ago"]))
        session.commit()
    _ = admin
    return {"created": True, "systems": len(sc_data["systems"]), "incidents": len(sc_data["incidents"]),
            "evidence": session.scalar(select(func.count()).select_from(Evidence))}
