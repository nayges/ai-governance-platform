from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app import db, models  # noqa: F401


def test_all_entities_exist_with_constraints():
    insp = inspect(db.get_engine())
    tables = set(insp.get_table_names())
    assert {"ai_systems", "risks", "controls", "evidence", "reviews", "incidents", "audit_events",
            "assessments", "system_controls", "users"} <= tables
    checks = {c["name"] for c in insp.get_check_constraints("reviews")}
    assert {"ck_review_four_eyes", "ck_review_decided"} <= checks
    assert "ck_evidence_four_eyes" in {c["name"] for c in insp.get_check_constraints("evidence")}


def test_models_and_migration_do_not_drift():
    with db.get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), db.Base.metadata)
    assert diff == []


def test_append_only_trigger_installed():
    with db.get_engine().connect() as conn:
        n = conn.execute(text("SELECT count(*) FROM pg_trigger WHERE tgname = 'audit_events_no_update_delete'")).scalar()
    assert n == 1
