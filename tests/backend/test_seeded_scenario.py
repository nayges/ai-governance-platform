"""Acceptance: the FICTIONAL 15-system scenario end to end (numbers recorded in BENCHMARKS.md)."""
from datetime import date

import pytest
from conftest import as_user

from app.services import audit, governance as g, seed


@pytest.fixture
def seeded(session, settings):
    out = seed.seed_demo(session, settings)
    return session, settings, out


def test_seed_creates_scenario_and_is_idempotent(seeded):
    s, settings, out = seeded
    assert out == {"created": True, "systems": 15, "incidents": 3, "evidence": 102}
    assert seed.seed_demo(s, settings)["created"] is False


def test_portfolio_metrics(seeded):
    s, settings, _ = seeded
    m = g.portfolio_metrics(s, settings, date.today())
    assert m["tiers"] == {"high": 5, "medium": 4, "low": 3, "unacceptable": 1, "unassessed": 2}
    v = {x["key"]: x for x in m["metrics"]}
    assert (v["control_coverage"]["numerator"], v["control_coverage"]["denominator"]) == (115, 142)
    assert (v["evidence_completeness"]["numerator"], v["evidence_completeness"]["denominator"]) == (100, 142)
    assert (v["assessment_completion"]["numerator"], v["assessment_completion"]["denominator"]) == (13, 15)
    assert v["overdue_reviews"]["systems"] == ["SYS-001", "SYS-003", "SYS-005", "SYS-007", "SYS-009"]


def test_missing_evidence_and_gates_in_scenario(seeded):
    s, _, _ = seeded
    today = date.today()
    sys2 = g.get_system(s, "SYS-002")
    assert {(i["gate"], i.get("control_id")) for i in g.approval_gates(s, sys2, today)} == {
        ("evidence", "C-FAIRNESS-TEST"), ("evidence", "C-CONTEST"), ("control", "C-CONTEST")}
    sys3 = g.get_system(s, "SYS-003")
    gates3 = g.approval_gates(s, sys3, today)
    assert any("expired" in i["detail"] for i in gates3) and any(i["gate"] == "incident" for i in gates3)
    assert any(i["gate"] == "tier" for i in g.approval_gates(s, g.get_system(s, "SYS-006"), today))
    assert g.approval_gates(s, g.get_system(s, "SYS-012"), today) == []


def test_audit_chain_of_seeded_history_is_valid(seeded):
    s, _, _ = seeded
    v = audit.verify(s)
    assert v["valid"] and v["events"] > 300


def test_reviewer_can_approve_complete_system_via_api(client):
    assert client.post("/api/demo/seed", headers=as_user("u-avery")).json()["created"]
    queue = client.get("/api/reviews?status=requested", headers=as_user("u-sofia")).json()
    by_ref = {r["system"]["ref"]: r for r in queue}
    assert set(by_ref) == {"SYS-002", "SYS-003", "SYS-005", "SYS-012"} and by_ref["SYS-005"]["overdue"]
    r = client.post(f"/api/reviews/{by_ref['SYS-012']['id']}/approve", json={"note": "Complete"}, headers=as_user("u-sofia"))
    assert r.status_code == 200
    blocked = client.post(f"/api/reviews/{by_ref['SYS-002']['id']}/approve", json={}, headers=as_user("u-tomas"))
    assert blocked.status_code == 409 and len(blocked.json()["issues"]) == 3


def test_no_certification_claims_in_user_facing_text(client):
    client.post("/api/demo/seed", headers=as_user("u-avery"))
    meta = client.get("/api/meta").json()
    assert "Nothing here certifies compliance" in meta["disclaimer"]
    controls = client.get("/api/controls", headers=as_user("u-jordan")).json()
    assert len(controls) == 16
    sid = g_sid = client.get("/api/systems?q=SYS-001", headers=as_user("u-jordan")).json()[0]["id"]
    for p in client.get("/api/policies", headers=as_user("u-jordan")).json():
        md = client.get(f"/api/policies/{p['key']}/render?system_id={sid}", headers=as_user("u-jordan")).json()["markdown"]
        assert "Not legal advice" in md or "not legal advice" in md
        assert "certified" not in md.lower() and "compliant with" not in md.lower()
    _ = g_sid
