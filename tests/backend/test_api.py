"""API integration: brief routes, role separation, validation, idempotency, policies, dashboard."""
from datetime import datetime, timedelta, timezone

from conftest import ANSWERS_LOW, as_user, new_system


def _assess(client, sid, answers=ANSWERS_LOW, user="u-priya", submit=True):
    return client.post("/api/assessments", json={"system_id": sid, "answers": answers, "submit": submit}, headers=as_user(user))


def test_brief_routes_end_to_end(client):
    s = new_system(client)
    assert s["ref"] == "SYS-001" and s["approval_status"] == "draft"
    r = _assess(client, s["id"])
    assert r.status_code == 201 and r.json()["tier"] == "low"
    detail = client.get(f"/api/systems/{s['id']}", headers=as_user("u-jordan")).json()
    [ctrl] = detail["controls"]
    assert ctrl["control"]["id"] == "C-OWNER" and ctrl["missing_types"] == ["purpose statement"]
    assert client.patch(f"/api/system-controls/{ctrl['id']}", json={"status": "implemented"},
                        headers=as_user("u-priya")).status_code == 200
    ev = client.post("/api/evidence", json={"system_control_id": ctrl["id"], "evidence_type": "purpose statement",
                                            "title": "Purpose v1", "location": "https://docs.example/purpose",
                                            "sha256": "a" * 64}, headers=as_user("u-priya")).json()
    assert client.post(f"/api/evidence/{ev['id']}/accept", json={}, headers=as_user("u-tomas")).json()["status"] == "accepted"
    rv = client.post("/api/reviews", json={"system_id": s["id"]}, headers=as_user("u-priya")).json()
    assert rv["gates"] == []
    # role separation on the approval route
    assert client.post(f"/api/reviews/{rv['id']}/approve", json={}, headers=as_user("u-priya")).status_code == 403
    assert client.post(f"/api/reviews/{rv['id']}/approve", json={}, headers=as_user("u-avery")).status_code == 403
    assert client.post(f"/api/reviews/{rv['id']}/approve", json={}, headers=as_user("u-jordan")).status_code == 403
    ok = client.post(f"/api/reviews/{rv['id']}/approve", json={"note": "Looks complete"}, headers=as_user("u-sofia"))
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    assert client.post(f"/api/reviews/{rv['id']}/approve", json={}, headers=as_user("u-sofia")).status_code == 409
    exp = client.get("/api/audit/export", headers=as_user("u-jordan"))
    actions = [line.split('"action":"')[1].split('"')[0] for line in exp.text.splitlines()]
    assert actions[:2] == ["system.registered", "assessment.submitted"] and "review.approved" in actions


def test_blocked_approval_lists_gates(client):
    s = new_system(client)
    _assess(client, s["id"])
    rv = client.post("/api/reviews", json={"system_id": s["id"]}, headers=as_user("u-priya")).json()
    r = client.post(f"/api/reviews/{rv['id']}/approve", json={}, headers=as_user("u-sofia"))
    assert r.status_code == 409 and r.json()["detail"].startswith("Approval blocked")
    assert {i["gate"] for i in r.json()["issues"]} == {"control", "evidence"}
    rc = client.post(f"/api/reviews/{rv['id']}/request-changes", json={"note": "Add the purpose statement"},
                     headers=as_user("u-sofia"))
    assert rc.json()["status"] == "changes_requested"
    assert client.get(f"/api/systems/{s['id']}", headers=as_user("u-priya")).json()["system"]["approval_status"] == "changes_requested"


def test_role_permissions_on_writes(client):
    body = {"name": "Auditor system", "description": "desc", "purpose": "purpose", "business_unit": "BU", "model_type": "LLM"}
    assert client.post("/api/systems", json=body, headers=as_user("u-jordan")).status_code == 403
    assert client.post("/api/systems", json=body, headers=as_user("u-sofia")).status_code == 403
    assert client.post("/api/systems", json={**body, "owner_id": "u-marcus"}, headers=as_user("u-priya")).status_code == 403
    s = new_system(client)
    assert _assess(client, s["id"], user="u-marcus").status_code == 403       # not the owner
    assert _assess(client, s["id"], user="u-avery").status_code == 201        # admin may
    assert client.patch(f"/api/systems/{s['id']}", json={"purpose": "changed"}, headers=as_user("u-marcus")).status_code == 403
    assert client.post("/api/reminders/run", headers=as_user("u-priya")).status_code == 403


def test_validation_errors_are_clear(client):
    s = new_system(client)
    assert client.post("/api/systems", json={"name": "x"}, headers=as_user("u-priya")).status_code == 422
    dup = client.post("/api/systems", json={"name": "test claims model", "description": "desc", "purpose": "purpose",
                                            "business_unit": "BU", "model_type": "LLM"}, headers=as_user("u-priya"))
    assert dup.status_code == 409 and "already exists" in dup.json()["detail"]
    bad = _assess(client, s["id"], answers={"q_decision": "maybe"})
    assert bad.status_code == 422 and "Invalid answer" in bad.json()["detail"]
    incomplete = _assess(client, s["id"], answers={"q_decision": "significant_decision"})
    assert incomplete.status_code == 422 and "q_autonomy" in incomplete.json()["issues"]
    _assess(client, s["id"])
    ctrl = client.get(f"/api/systems/{s['id']}", headers=as_user("u-priya")).json()["controls"][0]
    for loc in ("javascript:alert(1)", "http://insecure.example/doc"):
        r = client.post("/api/evidence", json={"system_control_id": ctrl["id"], "evidence_type": "purpose statement",
                                               "title": "t", "location": loc}, headers=as_user("u-priya"))
        assert r.status_code == 422
    wrong_type = client.post("/api/evidence", json={"system_control_id": ctrl["id"], "evidence_type": "model card",
                                                    "title": "Model card", "location": "DOC-9"}, headers=as_user("u-priya"))
    assert wrong_type.status_code == 422 and "expects evidence" in wrong_type.json()["detail"]
    naive = client.post("/api/incidents", json={"system_id": s["id"], "severity": "low", "title": "abc",
                                                "description": "desc", "occurred_at": "2026-01-01T10:00:00"},
                        headers=as_user("u-priya"))
    assert naive.status_code == 422
    future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    f = client.post("/api/incidents", json={"system_id": s["id"], "severity": "low", "title": "abc", "description": "desc",
                                            "occurred_at": future}, headers=as_user("u-priya"))
    assert f.status_code == 422 and "future" in f.json()["detail"]
    assert client.get("/api/systems/nope", headers=as_user("u-priya")).status_code == 404
    extra = client.post("/api/reviews", json={"system_id": s["id"], "sneaky": 1}, headers=as_user("u-priya"))
    assert extra.status_code == 422


def test_idempotency_key(client):
    body = {"name": "Idem system", "description": "desc", "purpose": "purpose", "business_unit": "BU", "model_type": "LLM"}
    h = {**as_user("u-priya"), "Idempotency-Key": "create-idem-1"}
    a = client.post("/api/systems", json=body, headers=h)
    b = client.post("/api/systems", json=body, headers=h)
    assert a.status_code == b.status_code == 201 and a.json()["id"] == b.json()["id"]
    assert b.headers.get("idempotent-replay") == "true"
    c = client.post("/api/systems", json={**body, "name": "Other"}, headers=h)
    assert c.status_code == 422 and "different request" in c.json()["detail"]
    assert len(client.get("/api/systems", headers=as_user("u-priya")).json()) == 1


def test_incident_api_and_filters(client):
    s = new_system(client)
    when = datetime.now(timezone.utc).isoformat()
    i = client.post("/api/incidents", json={"system_id": s["id"], "severity": "medium", "title": "Odd output",
                                            "description": "Customer saw a wrong amount", "occurred_at": when},
                    headers=as_user("u-marcus"))
    assert i.status_code == 201 and i.json()["ref"] == "INC-001"
    assert client.post("/api/incidents", json={"system_id": s["id"], "severity": "low", "title": "x" * 5,
                                               "description": "desc", "occurred_at": when},
                       headers=as_user("u-jordan")).status_code == 403
    iid = i.json()["id"]
    assert client.post(f"/api/incidents/{iid}/status", json={"status": "investigating"},
                       headers=as_user("u-marcus")).json()["status"] == "investigating"
    assert client.post(f"/api/incidents/{iid}/status", json={"status": "resolved", "resolution": "Root cause fixed."},
                       headers=as_user("u-sofia")).json()["status"] == "resolved"
    assert client.get("/api/incidents?status=open", headers=as_user("u-sofia")).json() == []
    assert client.get("/api/systems?tier=unassessed&q=claims", headers=as_user("u-sofia")).json()[0]["id"] == s["id"]


def test_policy_templates_render_with_disclaimer(client):
    s = new_system(client)
    _assess(client, s["id"])
    keys = {p["key"] for p in client.get("/api/policies", headers=as_user("u-priya")).json()}
    assert keys == {"ai-acceptable-use", "human-oversight-procedure", "ai-incident-response", "model-change-management"}
    r = client.get(f"/api/policies/ai-acceptable-use/render?system_id={s['id']}", headers=as_user("u-priya")).json()
    assert "Test Claims Model (SYS-001)" in r["markdown"] and "**is not legal advice**" in r["markdown"]
    assert "C-OWNER" in r["markdown"] and r["unresolved_placeholders"] == []
    assert "not a certification" in r["disclaimer"].lower()
    assert client.get(f"/api/policies/..%2Fetc/render?system_id={s['id']}", headers=as_user("u-priya")).status_code == 404


def test_preview_and_questionnaire(client):
    q = client.get("/api/questionnaire", headers=as_user("u-priya")).json()
    assert len(q["questions"]) == 12 and "NOT a legal classification" in q["_note"]
    p = client.post("/api/assessments/preview", json={"answers": {"q_untrusted_input": "yes"}}, headers=as_user("u-priya")).json()
    assert p["points"] == 2 and p["triggered_risks"][0]["key"] == "R-INJECTION"


def test_dashboard_meta_and_reminders(client):
    meta = client.get("/api/meta").json()
    assert meta["mode"] == "demo" and len(meta["personas"]) == 7 and "not a legal" in meta["disclaimer"]
    s = new_system(client)
    _assess(client, s["id"])
    d = client.get("/api/dashboard", headers=as_user("u-jordan")).json()
    m = {x["key"]: x for x in d["metrics"]}
    assert m["assessment_completion"]["value"] == 1.0 and m["control_coverage"]["value"] == 0.0
    assert m["evidence_completeness"]["denominator"] == 1 and "method" in m["overdue_reviews"]
    assert client.get("/api/reminders", headers=as_user("u-jordan")).json()["items"] == []
    assert client.post("/api/reminders/run", headers=as_user("u-avery")).json()["external_notifications_sent"] == 0
