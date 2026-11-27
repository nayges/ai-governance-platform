"""Inventory → assessment → control mapping → evidence → review → monitoring, through the service layer."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from conftest import ANSWERS_HIGH, ANSWERS_LOW
from sqlalchemy import select

from app.models import Review, Risk, SystemControl
from app.services import audit, governance as g

OWNER, OTHER_OWNER = g.Actor("u-priya", "Priya", "owner"), g.Actor("u-marcus", "Marcus", "owner")
REVIEWER, REVIEWER2 = g.Actor("u-sofia", "Sofia", "reviewer"), g.Actor("u-tomas", "Tomás", "reviewer")
ADMIN, AUDITOR = g.Actor("u-avery", "Avery", "admin"), g.Actor("u-jordan", "Jordan", "auditor")
TODAY = date(2026, 6, 1)


def _system(session, name="Claims Triage"):
    return g.create_system(session, OWNER, {"name": name, "description": "Triage model", "purpose": "Prioritise",
                                            "business_unit": "Claims", "model_type": "GBM"})


def _evidence_all(session, system, reviewer=REVIEWER, valid_until=None):
    for r in g.control_rows(session, system, TODAY):
        if r["sc"].status == "planned":
            g.update_control(session, OWNER, r["sc"], "implemented", None)
        for t in r["missing_types"]:
            e = g.submit_evidence(session, OWNER, r["sc"], {"evidence_type": t, "title": f"{t} v1", "location": "DOC-1",
                                                            "valid_until": valid_until}, TODAY)
            g.review_evidence(session, reviewer, e, True, None, TODAY)


def test_full_lifecycle_to_approval(session, settings):
    s = _system(session)
    a = g.save_assessment(session, OWNER, s, {"q_decision": "significant_decision"}, False, settings, TODAY)
    assert a.status == "draft" and a.answered_count == 1 and s.risk_tier is None
    with pytest.raises(g.GovernanceError, match="All questions"):
        g.save_assessment(session, OWNER, s, {"q_decision": "significant_decision"}, True, settings, TODAY)
    a = g.save_assessment(session, OWNER, s, ANSWERS_HIGH, True, settings, TODAY)
    assert (a.status, s.risk_tier, s.risk_score, s.approval_status) == ("submitted", "high", Decimal("40.9"), "assessed")
    risks = {r.key: r for r in session.scalars(select(Risk).where(Risk.system_id == s.id))}
    assert set(risks) == {"R-FAIRNESS", "R-PRIVACY", "R-DRIFT", "R-SCALE"}
    assert risks["R-FAIRNESS"].inherent_score == 15 and risks["R-FAIRNESS"].residual_score == Decimal("15.0")
    mapped = {r["sc"].control_id: r["sc"].reasons for r in g.control_rows(session, s, TODAY)}
    assert "required for high tier" in mapped["C-FAIRNESS-TEST"] and "mitigates R-FAIRNESS" in mapped["C-FAIRNESS-TEST"]
    assert mapped["C-PIA"] == ["mitigates R-PRIVACY"]            # risk-triggered, not tier-required
    review = g.request_review(session, OWNER, s, "initial", settings, TODAY)
    with pytest.raises(g.GovernanceError) as blocked:
        g.approve_review(session, REVIEWER, review, None, settings, TODAY)
    gates = {i["gate"] for i in blocked.value.details}
    assert blocked.value.status == 409 and {"control", "evidence", "risk"} <= gates
    _evidence_all(session, s)
    assert g.approval_gates(session, s, TODAY) == []
    session.refresh(risks["R-FAIRNESS"])
    assert risks["R-FAIRNESS"].residual_score == Decimal("4.5")   # 15 × (1 − 0.7 × 3/3)
    g.approve_review(session, REVIEWER, review, "ok", settings, TODAY)
    assert s.approval_status == "approved" and s.next_review_due == TODAY + timedelta(days=90)
    m = g.system_metrics(session, s, TODAY)
    assert m["control_coverage"] == 1.0 and m["evidence_completeness"] == 1.0
    session.commit()
    assert audit.verify(session)["valid"]


def test_separation_of_duties(session, settings):
    s = _system(session)
    g.save_assessment(session, OWNER, s, ANSWERS_LOW, True, settings, TODAY)
    sc = session.scalar(select(SystemControl).where(SystemControl.system_id == s.id))
    with pytest.raises(g.GovernanceError, match="owner or an admin"):
        g.submit_evidence(session, OTHER_OWNER, sc, {"evidence_type": "purpose statement", "title": "x", "location": "D"})
    e = g.submit_evidence(session, OWNER, sc, {"evidence_type": "purpose statement", "title": "Purpose", "location": "D"}, TODAY)
    with pytest.raises(g.GovernanceError, match="Role 'owner'"):
        g.review_evidence(session, OWNER, e, True, None)
    with pytest.raises(g.GovernanceError, match="at least 10"):
        g.review_evidence(session, REVIEWER, e, False, "no")
    review = g.request_review(session, OWNER, s, "initial", settings, TODAY)
    with pytest.raises(g.GovernanceError, match="Role 'admin'"):
        g.approve_review(session, ADMIN, review, None, settings, TODAY)
    with pytest.raises(g.GovernanceError, match="already has an open review"):
        g.request_review(session, OWNER, s, "initial", settings, TODAY)
    # a reviewer who requested a review cannot decide it; one who owns a system cannot decide its reviews
    s2 = g.create_system(session, ADMIN, {"name": "Ops bot", "description": "d", "purpose": "p", "business_unit": "IT",
                                          "model_type": "LLM", "owner_id": "u-avery"})
    g.save_assessment(session, ADMIN, s2, ANSWERS_LOW, True, settings, TODAY)
    rv2 = g.request_review(session, ADMIN, s2, "initial", settings, TODAY)
    rv2.requested_by = REVIEWER.id
    with pytest.raises(g.GovernanceError, match="requester cannot decide"):
        g.approve_review(session, REVIEWER, rv2, None, settings, TODAY)
    with pytest.raises(g.GovernanceError, match="Auditors cannot"):
        g.request_review(session, AUDITOR, s2, "initial", settings, TODAY)


def test_not_applicable_needs_justification_and_reassessment_remaps(session, settings):
    s = _system(session)
    g.save_assessment(session, OWNER, s, ANSWERS_HIGH, True, settings, TODAY)
    sc = session.scalar(select(SystemControl).where(SystemControl.system_id == s.id, SystemControl.control_id == "C-PIA"))
    with pytest.raises(g.GovernanceError, match="20 characters"):
        g.update_control(session, OWNER, sc, "not_applicable", "n/a")
    g.update_control(session, OWNER, sc, "not_applicable", "Only pseudonymised claim ids are processed in this model.")
    # re-assess as low: high-tier controls without evidence are dropped; risks no longer triggered are closed
    g.save_assessment(session, OWNER, s, ANSWERS_LOW, True, settings, TODAY)
    assert s.risk_tier == "low"
    left = {x.control_id for x in session.scalars(select(SystemControl).where(SystemControl.system_id == s.id))}
    assert "C-OWNER" in left and "C-FAIRNESS-TEST" not in left
    assert "C-PIA" in left       # kept (not 'planned'), but no longer required
    assert {r.status for r in session.scalars(select(Risk).where(Risk.system_id == s.id))} == {"closed"}


def test_expired_evidence_blocks_approval(session, settings):
    s = _system(session)
    g.save_assessment(session, OWNER, s, ANSWERS_LOW, True, settings, TODAY)
    _evidence_all(session, s, valid_until=TODAY + timedelta(days=10))
    later = TODAY + timedelta(days=11)
    issues = g.approval_gates(session, s, later)
    assert issues == [{"gate": "evidence", "control_id": "C-OWNER", "detail": "Evidence 'purpose statement' expired"}]
    assert g.system_metrics(session, s, later)["missing_evidence"][0]["expired"] == ["purpose statement"]


def test_unacceptable_tier_cannot_be_approved(session, settings):
    s = _system(session)
    g.save_assessment(session, OWNER, s, {**ANSWERS_LOW, "q_manipulation": "yes"}, True, settings, TODAY)
    assert s.risk_tier == "unacceptable"
    assert any(i["gate"] == "tier" for i in g.approval_gates(session, s, TODAY))


def test_serious_incident_opens_review_and_blocks_approval(session, settings):
    s = _system(session)
    g.save_assessment(session, OWNER, s, ANSWERS_LOW, True, settings, TODAY)
    _evidence_all(session, s)
    when = datetime(2026, 5, 31, 9, tzinfo=timezone.utc)
    i = g.report_incident(session, OTHER_OWNER, s, {"severity": "high", "title": "Wrong answer", "description": "d",
                                                    "occurred_at": when}, settings, TODAY)
    rv = session.scalar(select(Review).where(Review.system_id == s.id))
    assert rv.kind == "incident" and rv.due_date == TODAY + timedelta(days=7)
    assert any(x["gate"] == "incident" for x in g.approval_gates(session, s, TODAY))
    with pytest.raises(g.GovernanceError, match="reviewer or admin"):
        g.update_incident(session, OWNER, i, "resolved", "Fixed the index and added a test.")
    with pytest.raises(g.GovernanceError, match="Resolution"):
        g.update_incident(session, REVIEWER, i, "resolved", "")
    g.update_incident(session, REVIEWER, i, "resolved", "Fixed the index and added a regression test.", TODAY)
    with pytest.raises(g.GovernanceError, match="Cannot move"):
        g.update_incident(session, REVIEWER, i, "investigating", None)
    g.approve_review(session, REVIEWER2, rv, "Incident closed", settings, TODAY)
    assert s.approval_status == "approved"


def test_reminders_and_idempotent_run(session, settings):
    s = _system(session)
    g.save_assessment(session, OWNER, s, ANSWERS_LOW, True, settings, TODAY)
    _evidence_all(session, s)
    g.approve_review(session, REVIEWER, g.request_review(session, OWNER, s, "initial", settings, TODAY), None, settings, TODAY)
    assert s.next_review_due == TODAY + timedelta(days=365)
    assert g.reminders(session, settings, TODAY) == []
    soon = s.next_review_due - timedelta(days=5)
    assert g.reminders(session, settings, soon)[0]["kind"] == "periodic_due_soon"
    late = s.next_review_due + timedelta(days=3)
    assert g.reminders(session, settings, late)[0]["kind"] == "periodic_overdue"
    first = g.run_reminders(session, ADMIN, settings, late)
    assert len(first["reviews_opened"]) == 1 and first["external_notifications_sent"] == 0
    assert g.run_reminders(session, ADMIN, settings, late)["reviews_opened"] == []   # idempotent
    assert g.portfolio_metrics(session, settings, late)["metrics"][3]["value"] == 1  # still overdue until decided
    with pytest.raises(g.GovernanceError, match="Role 'owner'"):
        g.run_reminders(session, OWNER, settings, late)


def test_risk_acceptance_rules(session, settings):
    s = _system(session)
    g.save_assessment(session, OWNER, s, ANSWERS_HIGH, True, settings, TODAY)
    r = session.scalar(select(Risk).where(Risk.system_id == s.id, Risk.key == "R-FAIRNESS"))
    with pytest.raises(g.GovernanceError, match="Role 'owner'"):
        g.accept_risk(session, OWNER, r, "x" * 30)
    with pytest.raises(g.GovernanceError, match="20 characters"):
        g.accept_risk(session, REVIEWER, r, "fine")
    g.accept_risk(session, REVIEWER, r, "Accepted for a 3-month pilot with weekly fairness monitoring.")
    assert not any(i["gate"] == "risk" and "R-FAIRNESS" in i["detail"] for i in g.approval_gates(session, s, TODAY))
