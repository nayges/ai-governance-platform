"""Hash-chained, append-only audit log: verification, tamper detection, exports."""
import csv
import hashlib
import hmac
import io
import json

import pytest
from conftest import as_user, new_system
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import db
from app.services import audit
from app.services.governance import Actor

ADMIN = Actor("u-avery", "Avery Chen", "admin")


def _events(session, n=5):
    for i in range(n):
        audit.record(session, ADMIN, "test.event", "thing", f"t{i}", {"i": i, "note": "=cmd|' /C calc'!A0" if i == 2 else "ok"})
    session.commit()


def test_chain_links_and_verifies(session):
    _events(session)
    rows = session.execute(text("SELECT seq, prev_hash, hash FROM audit_events ORDER BY seq")).all()
    assert rows[0].prev_hash == audit.GENESIS and all(rows[i].prev_hash == rows[i - 1].hash for i in range(1, 5))
    v = audit.verify(session)
    assert v["valid"] and v["checked"] == 5 and v["head_hash"] == rows[-1].hash


def test_update_and_delete_are_blocked_by_the_database(session):
    _events(session, 2)
    for stmt in ("UPDATE audit_events SET action = 'x' WHERE seq = 1", "DELETE FROM audit_events WHERE seq = 1"):
        with db.get_engine().begin() as conn, pytest.raises(DBAPIError, match="append-only"):
            conn.execute(text(stmt))


def _tamper(sql: str):
    """Simulate a privileged attacker who disables the trigger (e.g. a DBA)."""
    with db.get_engine().begin() as conn:
        conn.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_no_update_delete"))
        conn.execute(text(sql))
        conn.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_no_update_delete"))


def test_tampered_content_is_detected_at_the_exact_event(session):
    _events(session)
    _tamper("""UPDATE audit_events SET details = '{"i": 99, "note": "ok"}' WHERE seq = 3""")
    session.expire_all()
    v = audit.verify(session)
    assert not v["valid"] and v["first_invalid_seq"] == 3 and v["reason"] == "content hash mismatch"


def test_deleted_event_is_detected(session):
    _events(session)
    _tamper("DELETE FROM audit_events WHERE seq = 2")
    session.expire_all()
    v = audit.verify(session)
    assert not v["valid"] and v["first_invalid_seq"] == 3 and v["reason"] == "sequence gap"


def test_export_jsonl_and_csv_with_manifest(client, monkeypatch):
    new_system(client)
    r = client.get("/api/audit/export?format=jsonl", headers=as_user("u-jordan"))
    assert r.status_code == 200
    body = r.text
    assert r.headers["x-export-sha256"] == hashlib.sha256(body.encode()).hexdigest()
    assert r.headers["x-chain-valid"] == "true"
    lines = [json.loads(x) for x in body.splitlines()]
    assert audit.verify_events(lines)["valid"]          # an export can be verified offline
    assert lines[-1]["hash"] == r.headers["x-chain-head"]
    c = client.get("/api/audit/export?format=csv", headers=as_user("u-jordan"))
    rows = list(csv.DictReader(io.StringIO(c.text)))
    assert rows[0]["action"] == "system.registered"
    # the export itself is audited
    ev = client.get("/api/audit/events?action=audit.exported", headers=as_user("u-jordan")).json()
    assert len(ev) == 2 and ev[0]["actor_id"] == "u-jordan"


def test_export_csv_neutralises_formulas_and_signs_when_key_set(session, settings):
    _events(session)
    audit.record(session, ADMIN, "test.event", "thing", '=HYPERLINK("http://evil.example")', {})
    session.commit()
    body, manifest = audit.export(session, "csv", None, None, "k" * 32)
    cells = [c for row in csv.reader(io.StringIO(body)) for c in row]
    assert "'=HYPERLINK(\"http://evil.example\")" in cells
    assert not any(c.startswith(("=", "+", "@")) for c in cells)
    assert manifest["signature"] == hmac.new(b"k" * 32, manifest["export_sha256"].encode(), hashlib.sha256).hexdigest()


def test_only_auditor_or_admin_can_export(client):
    assert client.get("/api/audit/export", headers=as_user("u-priya")).status_code == 403
    assert client.get("/api/audit/export", headers=as_user("u-sofia")).status_code == 403
    assert client.get("/api/audit/export", headers=as_user("u-avery")).status_code == 200
