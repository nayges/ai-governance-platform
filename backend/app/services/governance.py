"""Inventory → assessment → control mapping → evidence → review → monitoring.

All state changes go through this module so that permissions, separation of duties and the audit chain are
enforced in one place. Functions take `today` / `now` so the seeded history and the tests are deterministic.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import (AISystem, Assessment, Control, Evidence, Incident, Review, Risk, SystemControl, User)
from . import audit, catalog, scoring


class GovernanceError(Exception):
    def __init__(self, status: int, message: str, details: list | None = None):
        super().__init__(message)
        self.status, self.message, self.details = status, message, details or []


@dataclass(frozen=True)
class Actor:
    id: str
    name: str
    role: str


def actor_of(user: User) -> Actor:
    return Actor(user.id, user.name, user.role)


def at(day: date) -> datetime:
    return datetime.combine(day, time(14, 0), tzinfo=timezone.utc)


def require(actor: Actor, *roles: str, what: str) -> None:
    if actor.role not in roles:
        raise GovernanceError(403, f"Role '{actor.role}' cannot {what} (allowed: {', '.join(roles)})")


def require_owner_or_admin(actor: Actor, system: AISystem, what: str) -> None:
    if actor.role == "admin" or (actor.role == "owner" and system.owner_id == actor.id):
        return
    raise GovernanceError(403, f"Only the system owner or an admin can {what}")


def get_system(session: Session, system_id: str) -> AISystem:
    s = session.get(AISystem, system_id)
    if s is None:
        s = session.scalar(select(AISystem).where(AISystem.ref == system_id))
    if s is None:
        raise GovernanceError(404, "AI system not found")
    return s


# ---------------------------------------------------------------- inventory
def next_ref(session: Session, model, prefix: str) -> str:
    n = session.scalar(select(func.count()).select_from(model)) or 0
    while True:
        n += 1
        ref = f"{prefix}-{n:03d}"
        if session.scalar(select(model.id).where(model.ref == ref)) is None:
            return ref


def create_system(session: Session, actor: Actor, data: dict) -> AISystem:
    require(actor, "admin", "owner", what="register AI systems")
    owner_id = data.get("owner_id") or actor.id
    if actor.role == "owner" and owner_id != actor.id:
        raise GovernanceError(403, "Owners can only register systems they own")
    owner = session.get(User, owner_id)
    if owner is None or not owner.active or owner.role not in ("owner", "admin"):
        raise GovernanceError(422, "owner_id must be an active user with role owner or admin")
    if session.scalar(select(AISystem.id).where(func.lower(AISystem.name) == data["name"].lower())):
        raise GovernanceError(409, f"An AI system named '{data['name']}' already exists")
    s = AISystem(ref=data.get("ref") or next_ref(session, AISystem, "SYS"), name=data["name"],
                 description=data["description"], purpose=data["purpose"], business_unit=data["business_unit"],
                 owner_id=owner_id, vendor=data.get("vendor"), model_type=data["model_type"],
                 deployment_status=data.get("deployment_status", "proposed"))
    session.add(s)
    session.flush()
    audit.record(session, actor, "system.registered", "ai_system", s.id,
                 {"ref": s.ref, "name": s.name, "owner_id": owner_id, "deployment_status": s.deployment_status})
    return s


def update_system(session: Session, actor: Actor, system: AISystem, changes: dict) -> AISystem:
    require_owner_or_admin(actor, system, "edit this system")
    diff = {}
    for k, v in changes.items():
        if v is not None and getattr(system, k) != v:
            diff[k] = {"from": getattr(system, k), "to": v}
            setattr(system, k, v)
    if diff:
        audit.record(session, actor, "system.updated", "ai_system", system.id, {"changes": diff})
    return system


# ---------------------------------------------------------------- assessment
def save_assessment(session: Session, actor: Actor, system: AISystem, answers: dict[str, str], submit: bool,
                    settings: Settings, today: date | None = None) -> Assessment:
    require_owner_or_admin(actor, system, "complete this system's risk assessment")
    today = today or date.today()
    try:
        result = scoring.score(answers)
    except scoring.ScoringError as exc:
        raise GovernanceError(422, str(exc)) from exc
    a = session.scalar(select(Assessment).where(Assessment.system_id == system.id, Assessment.status == "draft"))
    if a is None:
        a = Assessment(system_id=system.id, questionnaire_version=result["questionnaire_version"],
                       question_count=result["question_count"], created_by=actor.id, created_at=at(today))
        session.add(a)
    a.answers, a.answered_count, a.updated_at = dict(answers), result["answered"], at(today)
    if submit:
        if not result["complete"]:
            missing = [r["question"] for r in result["rows"] if r["answer"] is None]
            raise GovernanceError(422, "All questions must be answered before submitting", missing)
        a.status, a.score, a.tier = "submitted", Decimal(str(result["score"])), result["tier"]
        a.breakdown = {k: result[k] for k in ("points", "max_points", "flags", "categories", "rows", "formula", "thresholds")}
        a.submitted_by, a.submitted_at = actor.id, at(today)
    session.flush()
    audit.record(session, actor, "assessment.submitted" if submit else "assessment.saved", "assessment", a.id,
                 {"system_id": system.id, "answered": result["answered"], "of": result["question_count"],
                  **({"score": result["score"], "tier": result["tier"], "flags": [f["question"] for f in result["flags"]]}
                     if submit else {})})
    if submit:
        _apply_assessment(session, actor, system, a, settings, today)
    return a


def _apply_assessment(session: Session, actor: Actor, system: AISystem, a: Assessment, settings: Settings,
                      today: date) -> None:
    previous_tier = system.risk_tier
    system.risk_score, system.risk_tier = a.score, a.tier
    if system.approval_status not in ("in_review",):
        system.approval_status = "assessed"
    triggered = scoring.triggered_risks(a.answers)
    keys = {t["key"] for t in triggered}
    existing = {r.key: r for r in session.scalars(select(Risk).where(Risk.system_id == system.id))}
    for t in triggered:
        r = existing.get(t["key"])
        if r is None:
            r = Risk(system_id=system.id, key=t["key"], source="assessment", created_at=at(today))
            session.add(r)
        elif r.status == "closed":
            r.status = "open"
        r.assessment_id, r.title, r.category = a.id, t["title"], t["category"]
        r.likelihood, r.impact, r.inherent_score = t["likelihood"], t["impact"], t["likelihood"] * t["impact"]
        r.residual_score = Decimal(r.inherent_score)  # recomputed below once the control mapping exists
        r.mitigating_controls, r.triggered_by = t["mitigations"], t["triggered_by"]
    for key, r in existing.items():
        if key not in keys and r.source == "assessment" and r.status != "closed":
            r.status = "closed"
    # control mapping = controls required for the tier ∪ controls that mitigate triggered risks
    wanted: dict[str, list[str]] = {}
    for c in session.scalars(select(Control)):
        if a.tier in c.required_for_tiers:
            wanted.setdefault(c.id, []).append(f"required for {a.tier} tier")
    for t in triggered:
        for cid in t["mitigations"]:
            wanted.setdefault(cid, []).append(f"mitigates {t['key']}")
    current = {sc.control_id: sc for sc in session.scalars(select(SystemControl).where(SystemControl.system_id == system.id))}
    added, dropped = [], []
    for cid, reasons in wanted.items():
        sc = current.get(cid)
        if sc is None:
            session.add(SystemControl(system_id=system.id, control_id=cid, reasons=reasons, status="planned",
                                      created_at=at(today)))
            added.append(cid)
        else:
            sc.reasons = reasons
    for cid, sc in current.items():
        if cid not in wanted:
            has_evidence = session.scalar(select(func.count()).select_from(Evidence).where(Evidence.system_control_id == sc.id))
            if sc.status == "planned" and not has_evidence:
                session.delete(sc)
            else:
                sc.reasons = []
            dropped.append(cid)
    session.flush()
    recompute_residuals(session, system, today)
    audit.record(session, actor, "controls.mapped", "ai_system", system.id,
                 {"tier": a.tier, "previous_tier": previous_tier, "risks": sorted(keys), "controls_added": sorted(added),
                  "controls_no_longer_required": sorted(dropped)})


# ---------------------------------------------------------------- controls & evidence
def evidence_ok(e: Evidence, today: date) -> bool:
    return e.status == "accepted" and (e.valid_until is None or e.valid_until >= today)


def control_rows(session: Session, system: AISystem, today: date) -> list[dict]:
    out = []
    scs = session.scalars(select(SystemControl).where(SystemControl.system_id == system.id)
                          .order_by(SystemControl.control_id)).all()
    ev_by_sc: dict[str, list[Evidence]] = {}
    if scs:
        for e in session.scalars(select(Evidence).where(Evidence.system_control_id.in_([s.id for s in scs]))
                                 .order_by(Evidence.created_at)):
            ev_by_sc.setdefault(e.system_control_id, []).append(e)
    for sc in scs:
        evs = ev_by_sc.get(sc.id, [])
        required = list(sc.control.evidence_types)
        satisfied = [t for t in required if any(e.evidence_type == t and evidence_ok(e, today) for e in evs)]
        expired = [t for t in required if t not in satisfied and any(
            e.evidence_type == t and e.status == "accepted" and e.valid_until and e.valid_until < today for e in evs)]
        applicable = sc.status != "not_applicable" and bool(sc.reasons)
        out.append({"sc": sc, "control": sc.control, "evidence": evs, "required_types": required,
                    "satisfied_types": satisfied, "missing_types": [t for t in required if t not in satisfied],
                    "expired_types": expired, "applicable": applicable,
                    "evidence_complete": len(satisfied) == len(required)})
    return out


def update_control(session: Session, actor: Actor, sc: SystemControl, status: str, justification: str | None) -> SystemControl:
    system = session.get(AISystem, sc.system_id)
    require_owner_or_admin(actor, system, "update control status")
    if status == "not_applicable" and len((justification or "").strip()) < 20:
        raise GovernanceError(422, "Marking a control not applicable needs a justification of at least 20 characters")
    old = sc.status
    sc.status, sc.justification, sc.updated_by = status, (justification or None), actor.id
    session.flush()
    recompute_residuals(session, system, date.today())
    audit.record(session, actor, "control.status_changed", "system_control", sc.id,
                 {"system_id": system.id, "control_id": sc.control_id, "from": old, "to": status})
    return sc


def submit_evidence(session: Session, actor: Actor, sc: SystemControl, data: dict, today: date | None = None) -> Evidence:
    system = session.get(AISystem, sc.system_id)
    require_owner_or_admin(actor, system, "register evidence for this system")
    if data["evidence_type"] not in sc.control.evidence_types:
        raise GovernanceError(422, f"Control {sc.control_id} expects evidence of type: {', '.join(sc.control.evidence_types)}")
    today = today or date.today()
    if data.get("valid_until") and data["valid_until"] < today:
        raise GovernanceError(422, "valid_until is in the past")
    e = Evidence(system_control_id=sc.id, evidence_type=data["evidence_type"], title=data["title"],
                 location=data["location"], sha256=data.get("sha256"), valid_until=data.get("valid_until"),
                 submitted_by=actor.id, created_at=at(today))
    session.add(e)
    session.flush()
    audit.record(session, actor, "evidence.submitted", "evidence", e.id,
                 {"system_id": system.id, "control_id": sc.control_id, "type": e.evidence_type, "sha256": e.sha256})
    return e


def review_evidence(session: Session, actor: Actor, e: Evidence, accept: bool, note: str | None,
                    today: date | None = None) -> Evidence:
    require(actor, "reviewer", what="accept or reject evidence")
    if e.submitted_by == actor.id:
        raise GovernanceError(403, "Separation of duties: you cannot review evidence you submitted")
    if e.status != "submitted":
        raise GovernanceError(409, f"Evidence is already {e.status}")
    if not accept and len((note or "").strip()) < 10:
        raise GovernanceError(422, "Rejecting evidence needs a note of at least 10 characters")
    today = today or date.today()
    e.status, e.reviewed_by, e.review_note, e.reviewed_at = ("accepted" if accept else "rejected"), actor.id, note, at(today)
    session.flush()
    sc = session.get(SystemControl, e.system_control_id)
    system = session.get(AISystem, sc.system_id)
    recompute_residuals(session, system, today)
    audit.record(session, actor, "evidence.accepted" if accept else "evidence.rejected", "evidence", e.id,
                 {"system_id": system.id, "control_id": sc.control_id})
    return e


def recompute_residuals(session: Session, system: AISystem, today: date) -> None:
    """Residual = inherent × (1 − 0.7 × share of mitigating controls implemented AND fully evidenced)."""
    rows = {r["sc"].control_id: r for r in control_rows(session, system, today)}
    for risk in session.scalars(select(Risk).where(Risk.system_id == system.id)):
        mits = risk.mitigating_controls or []
        effective = sum(1 for c in mits if c in rows and rows[c]["sc"].status == "implemented" and rows[c]["evidence_complete"])
        share = Decimal(effective) / Decimal(len(mits)) if mits else Decimal(0)
        risk.residual_score = (Decimal(risk.inherent_score) * (1 - Decimal("0.7") * share)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP)


def accept_risk(session: Session, actor: Actor, risk: Risk, rationale: str) -> Risk:
    require(actor, "reviewer", what="accept residual risk")
    system = session.get(AISystem, risk.system_id)
    if system.owner_id == actor.id:
        raise GovernanceError(403, "Separation of duties: owners cannot accept risk on their own systems")
    if len(rationale.strip()) < 20:
        raise GovernanceError(422, "Risk acceptance needs a rationale of at least 20 characters")
    risk.status, risk.accepted_by, risk.acceptance_rationale = "accepted", actor.id, rationale.strip()
    audit.record(session, actor, "risk.accepted", "risk", risk.id, {"system_id": system.id, "key": risk.key,
                                                                    "residual": float(risk.residual_score)})
    return risk


# ---------------------------------------------------------------- metrics & gates
def system_metrics(session: Session, system: AISystem, today: date) -> dict:
    rows = [r for r in control_rows(session, system, today) if r["sc"].reasons]
    applicable = [r for r in rows if r["sc"].status != "not_applicable"]
    implemented = [r for r in applicable if r["sc"].status == "implemented"]
    req = sum(len(r["required_types"]) for r in applicable)
    sat = sum(len(r["satisfied_types"]) for r in applicable)
    latest = latest_submitted(session, system.id)
    draft = session.scalar(select(Assessment).where(Assessment.system_id == system.id, Assessment.status == "draft"))
    open_review = session.scalar(select(Review).where(Review.system_id == system.id, Review.status == "requested"))
    overdue = bool((system.next_review_due and system.next_review_due < today)
                   or (open_review and open_review.due_date < today))
    open_incidents = session.scalars(select(Incident).where(Incident.system_id == system.id,
                                                            Incident.status != "resolved")).all()
    return {
        "assessment_status": "submitted" if latest else ("draft" if draft else "not_started"),
        "assessment_answered": (latest.answered_count if latest else draft.answered_count if draft else 0),
        "assessment_questions": (latest.question_count if latest else draft.question_count if draft
                                 else len(catalog.questionnaire()["questions"])),
        "controls_applicable": len(applicable), "controls_implemented": len(implemented),
        "control_coverage": round(len(implemented) / len(applicable), 4) if applicable else None,
        "evidence_required": req, "evidence_satisfied": sat,
        "evidence_completeness": round(sat / req, 4) if req else None,
        "missing_evidence": [{"control_id": r["sc"].control_id, "types": r["missing_types"], "expired": r["expired_types"]}
                             for r in applicable if r["missing_types"]],
        "open_risks": session.scalar(select(func.count()).select_from(Risk).where(
            Risk.system_id == system.id, Risk.status == "open")) or 0,
        "max_residual": float(session.scalar(select(func.max(Risk.residual_score)).where(
            Risk.system_id == system.id, Risk.status == "open")) or 0),
        "open_incidents": len(open_incidents),
        "open_serious_incidents": sum(1 for i in open_incidents if i.severity in ("high", "critical")),
        "review_overdue": overdue, "open_review_id": open_review.id if open_review else None,
        "open_review_due": open_review.due_date if open_review else None,
    }


def latest_submitted(session: Session, system_id: str) -> Assessment | None:
    return session.scalar(select(Assessment).where(Assessment.system_id == system_id, Assessment.status == "submitted")
                          .order_by(Assessment.submitted_at.desc()).limit(1))


def approval_gates(session: Session, system: AISystem, today: date) -> list[dict]:
    """Every condition that must hold before a reviewer may approve. Empty list = approvable."""
    issues = []
    latest = latest_submitted(session, system.id)
    if latest is None:
        issues.append({"gate": "assessment", "detail": "No submitted risk assessment"})
    elif latest.questionnaire_version != catalog.questionnaire()["version"]:
        issues.append({"gate": "assessment", "detail": "Assessment uses an outdated questionnaire version"})
    if system.risk_tier == "unacceptable":
        issues.append({"gate": "tier", "detail": "Potentially prohibited practice indicator: cannot be approved; "
                                                 "redesign and re-assess after legal review"})
    for r in control_rows(session, system, today):
        if not r["sc"].reasons or r["sc"].status == "not_applicable":
            continue
        if r["sc"].status != "implemented":
            issues.append({"gate": "control", "control_id": r["sc"].control_id, "detail": "Control not implemented"})
        for t in r["missing_types"]:
            issues.append({"gate": "evidence", "control_id": r["sc"].control_id,
                           "detail": f"Evidence '{t}' {'expired' if t in r['expired_types'] else 'missing or not accepted'}"})
    for i in session.scalars(select(Incident).where(Incident.system_id == system.id, Incident.status != "resolved",
                                                    Incident.severity.in_(("high", "critical")))):
        issues.append({"gate": "incident", "detail": f"Open {i.severity} incident {i.ref}"})
    for r in session.scalars(select(Risk).where(Risk.system_id == system.id, Risk.status == "open",
                                                Risk.residual_score >= 12)):
        issues.append({"gate": "risk", "detail": f"Residual risk {r.key} = {r.residual_score} (≥ 12) is neither mitigated nor accepted"})
    return issues


# ---------------------------------------------------------------- reviews
def request_review(session: Session, actor: Actor, system: AISystem, kind: str, settings: Settings,
                   today: date | None = None, due_date: date | None = None) -> Review:
    today = today or date.today()
    if actor.role == "auditor":
        raise GovernanceError(403, "Auditors cannot request reviews")
    if actor.role != "admin" and not (actor.role == "owner" and system.owner_id == actor.id) and kind != "incident":
        raise GovernanceError(403, "Only the system owner or an admin can request a review")
    if session.scalar(select(Review.id).where(Review.system_id == system.id, Review.status == "requested")):
        raise GovernanceError(409, "This system already has an open review")
    if kind != "incident" and latest_submitted(session, system.id) is None:
        raise GovernanceError(409, "Submit a risk assessment before requesting a review")
    r = Review(system_id=system.id, kind=kind, requested_by=actor.id, due_date=due_date or today + timedelta(days=14),
               created_at=at(today))
    session.add(r)
    if system.approval_status != "approved":  # an approved system stays approved while its periodic review runs
        system.approval_status = "in_review"
    session.flush()
    audit.record(session, actor, "review.requested", "review", r.id,
                 {"system_id": system.id, "kind": kind, "due_date": r.due_date.isoformat()})
    return r


def _check_decider(session: Session, actor: Actor, review: Review) -> AISystem:
    require(actor, "reviewer", what="decide reviews")
    if review.status != "requested":
        raise GovernanceError(409, f"Review is already {review.status}")
    system = session.get(AISystem, review.system_id)
    if system.owner_id == actor.id:
        raise GovernanceError(403, "Separation of duties: the system owner cannot decide its review")
    if review.requested_by == actor.id:
        raise GovernanceError(403, "Separation of duties: the requester cannot decide the same review")
    return system


def approve_review(session: Session, actor: Actor, review: Review, note: str | None, settings: Settings,
                   today: date | None = None) -> Review:
    system = _check_decider(session, actor, review)
    today = today or date.today()
    issues = approval_gates(session, system, today)
    if issues:
        raise GovernanceError(409, "Approval blocked: governance gates not met", issues)
    review.status, review.decided_by, review.decided_at, review.decision_note = "approved", actor.id, at(today), note
    review.gate_snapshot = {"checked_on": today.isoformat(), "issues": [], "metrics": _json_metrics(session, system, today)}
    system.approval_status, system.last_approved_at = "approved", at(today)
    system.next_review_due = today + timedelta(days=settings.cadence_days(system.risk_tier))
    session.flush()
    audit.record(session, actor, "review.approved", "review", review.id,
                 {"system_id": system.id, "kind": review.kind, "tier": system.risk_tier,
                  "next_review_due": system.next_review_due.isoformat()})
    return review


def decide_negative(session: Session, actor: Actor, review: Review, decision: str, note: str,
                    today: date | None = None) -> Review:
    system = _check_decider(session, actor, review)
    if len((note or "").strip()) < 10:
        raise GovernanceError(422, "A decision note of at least 10 characters is required")
    today = today or date.today()
    review.status, review.decided_by, review.decided_at, review.decision_note = decision, actor.id, at(today), note
    review.gate_snapshot = {"checked_on": today.isoformat(), "issues": approval_gates(session, system, today)}
    if system.approval_status != "approved":
        system.approval_status = "rejected" if decision == "rejected" else "changes_requested"
    session.flush()
    audit.record(session, actor, f"review.{decision}", "review", review.id, {"system_id": system.id, "kind": review.kind})
    return review


def _json_metrics(session: Session, system: AISystem, today: date) -> dict:
    m = system_metrics(session, system, today)
    return {k: (v.isoformat() if isinstance(v, date) else v) for k, v in m.items()}


# ---------------------------------------------------------------- incidents
def report_incident(session: Session, actor: Actor, system: AISystem, data: dict, settings: Settings,
                    today: date | None = None) -> Incident:
    if actor.role == "auditor":
        raise GovernanceError(403, "Auditors cannot report incidents (read-only role)")
    today = today or date.today()
    if data["occurred_at"] > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise GovernanceError(422, "occurred_at cannot be in the future")
    i = Incident(ref=data.get("ref") or next_ref(session, Incident, "INC"), system_id=system.id,
                 severity=data["severity"], title=data["title"], description=data["description"],
                 occurred_at=data["occurred_at"], reported_by=actor.id, created_at=at(today))
    session.add(i)
    session.flush()
    audit.record(session, actor, "incident.reported", "incident", i.id,
                 {"system_id": system.id, "ref": i.ref, "severity": i.severity})
    if i.severity in ("high", "critical") and not session.scalar(
            select(Review.id).where(Review.system_id == system.id, Review.status == "requested")):
        request_review(session, actor, system, "incident", settings, today, due_date=today + timedelta(days=7))
    return i


TRANSITIONS = {"open": {"investigating", "resolved"}, "investigating": {"resolved"}, "resolved": set()}


def update_incident(session: Session, actor: Actor, i: Incident, status: str, resolution: str | None,
                    today: date | None = None) -> Incident:
    if actor.role == "auditor":
        raise GovernanceError(403, "Auditors cannot change incidents")
    if status not in TRANSITIONS[i.status]:
        raise GovernanceError(409, f"Cannot move an incident from {i.status} to {status}")
    if status == "resolved":
        if actor.role not in ("reviewer", "admin"):
            raise GovernanceError(403, "Only a reviewer or admin can resolve incidents")
        if len((resolution or "").strip()) < 10:
            raise GovernanceError(422, "Resolution must describe the root cause and fix (≥ 10 characters)")
        i.resolution, i.resolved_by, i.resolved_at = resolution.strip(), actor.id, at(today or date.today())
    old, i.status = i.status, status
    session.flush()
    audit.record(session, actor, "incident.status_changed", "incident", i.id,
                 {"system_id": i.system_id, "from": old, "to": status})
    return i


# ---------------------------------------------------------------- reminders
def reminders(session: Session, settings: Settings, today: date) -> list[dict]:
    out = []
    horizon = today + timedelta(days=settings.reminder_window_days)
    for s in session.scalars(select(AISystem).where(AISystem.deployment_status != "retired").order_by(AISystem.ref)):
        open_review = session.scalar(select(Review).where(Review.system_id == s.id, Review.status == "requested"))
        if open_review and open_review.due_date < today:
            out.append({"system_id": s.id, "ref": s.ref, "name": s.name, "kind": "review_overdue",
                        "due_date": open_review.due_date, "days": (today - open_review.due_date).days,
                        "review_id": open_review.id, "owner_id": s.owner_id})
        elif s.next_review_due and s.next_review_due < today:
            out.append({"system_id": s.id, "ref": s.ref, "name": s.name, "kind": "periodic_overdue",
                        "due_date": s.next_review_due, "days": (today - s.next_review_due).days,
                        "review_id": open_review.id if open_review else None, "owner_id": s.owner_id})
        elif s.next_review_due and s.next_review_due <= horizon and not open_review:
            out.append({"system_id": s.id, "ref": s.ref, "name": s.name, "kind": "periodic_due_soon",
                        "due_date": s.next_review_due, "days": (s.next_review_due - today).days,
                        "review_id": None, "owner_id": s.owner_id})
    return out


def run_reminders(session: Session, actor: Actor, settings: Settings, today: date | None = None) -> dict:
    """Open periodic review requests for systems that are due. In-app only: no email/Slack is sent."""
    require(actor, "admin", what="run review reminders")
    today = today or date.today()
    created = []
    for r in reminders(session, settings, today):
        if r["kind"] in ("periodic_overdue", "periodic_due_soon") and r["review_id"] is None:
            system = session.get(AISystem, r["system_id"])
            rv = request_review(session, actor, system, "periodic", settings, today, due_date=max(r["due_date"], today))
            created.append({"system": system.ref, "review_id": rv.id, "due_date": rv.due_date.isoformat()})
    audit.record(session, actor, "reminders.run", "reminders", today.isoformat(),
                 {"reviews_opened": len(created), "external_notifications": 0})
    return {"reviews_opened": created, "external_notifications_sent": 0}


# ---------------------------------------------------------------- portfolio metrics
def portfolio_metrics(session: Session, settings: Settings, today: date) -> dict:
    systems = session.scalars(select(AISystem).where(AISystem.deployment_status != "retired")).all()
    per = {s.id: system_metrics(session, s, today) for s in systems}
    assessed = [s for s in systems if per[s.id]["assessment_status"] == "submitted"]
    applicable = sum(per[s.id]["controls_applicable"] for s in assessed)
    implemented = sum(per[s.id]["controls_implemented"] for s in assessed)
    req = sum(per[s.id]["evidence_required"] for s in assessed)
    sat = sum(per[s.id]["evidence_satisfied"] for s in assessed)
    overdue = sorted(s.ref for s in systems if per[s.id]["review_overdue"])
    tiers: dict[str, int] = {}
    for s in systems:
        tiers[s.risk_tier or "unassessed"] = tiers.get(s.risk_tier or "unassessed", 0) + 1

    def ratio(n, d):
        return round(n / d, 4) if d else None

    return {
        "as_of": today, "systems": len(systems), "tiers": tiers,
        "approval_status": {k: sum(1 for s in systems if s.approval_status == k) for k in
                            sorted({s.approval_status for s in systems})},
        "metrics": [
            {"key": "control_coverage", "label": "Control coverage", "value": ratio(implemented, applicable),
             "numerator": implemented, "denominator": applicable, "n_systems": len(assessed),
             "method": "Implemented applicable controls ÷ applicable controls (mapped by tier or risk, excluding justified N/A), over assessed systems."},
            {"key": "evidence_completeness", "label": "Evidence completeness", "value": ratio(sat, req),
             "numerator": sat, "denominator": req, "n_systems": len(assessed),
             "method": "Required evidence items with ACCEPTED and unexpired evidence ÷ required evidence items for applicable controls, over assessed systems."},
            {"key": "assessment_completion", "label": "Assessment completion", "value": ratio(len(assessed), len(systems)),
             "numerator": len(assessed), "denominator": len(systems), "n_systems": len(systems),
             "method": "Active (non-retired) systems with a submitted assessment on the current questionnaire ÷ active systems."},
            {"key": "overdue_reviews", "label": "Overdue reviews", "value": len(overdue), "numerator": len(overdue),
             "denominator": len(systems), "n_systems": len(systems), "systems": overdue,
             "method": "Systems whose periodic review date has passed, or whose open review is past its due date, as of today."},
        ],
        "per_system": {s.ref: per[s.id] for s in systems},
    }
