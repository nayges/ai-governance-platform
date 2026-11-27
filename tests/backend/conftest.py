import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://governance:governance_local_dev@localhost:5432/governance_test")
os.environ["APP_MODE"] = "demo"
os.environ["SAMPLE_DATA_DIR"] = str(ROOT / "sample-data")
os.environ["RATE_LIMIT_PER_MINUTE"] = "100000"
for k in ("USER_API_KEYS", "OIDC_ISSUER", "OIDC_AUDIENCE", "OIDC_JWKS_URL", "AUDIT_EXPORT_SIGNING_KEY"):
    os.environ.pop(k, None)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import db  # noqa: E402
from app.cli import migrate  # noqa: E402
from app.config import get_settings  # noqa: E402

ANSWERS_HIGH = {"q_decision": "significant_decision", "q_autonomy": "human_sample", "q_affected": "customers",
                "q_scale": "large", "q_personal_data": "personal", "q_model_type": "ml", "q_explainability": "partial",
                "q_third_party": "in_house", "q_untrusted_input": "no", "q_reversibility": "contestable",
                "q_biometric": "none", "q_manipulation": "no"}
ANSWERS_LOW = {"q_decision": "internal_productivity", "q_autonomy": "human_every", "q_affected": "internal",
               "q_scale": "small", "q_personal_data": "none", "q_model_type": "rules", "q_explainability": "full",
               "q_third_party": "in_house", "q_untrusted_input": "no", "q_reversibility": "easy",
               "q_biometric": "none", "q_manipulation": "no"}


@pytest.fixture(scope="session", autouse=True)
def _database():
    get_settings.cache_clear()
    db.reset_engine()
    with db.get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    migrate()  # the schema under test is the one produced by the Alembic migrations
    yield
    db.reset_engine()


def wipe() -> None:
    from app import models  # noqa: F401
    names = ", ".join(t.name for t in db.Base.metadata.sorted_tables)
    with db.get_engine().begin() as conn:  # TRUNCATE: the audit table rejects DELETE by design
        conn.execute(text(f"TRUNCATE {names} CASCADE"))


@pytest.fixture
def clean_db():
    wipe()
    from app.services.seed import ensure_reference_data
    with db.session_factory()() as s:
        ensure_reference_data(s)
    yield
    wipe()


@pytest.fixture
def settings():
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture
def session(clean_db):
    s = db.session_factory()()
    yield s
    s.close()


@pytest.fixture
def client(clean_db):
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
    get_settings.cache_clear()


def as_user(uid: str) -> dict:
    return {"X-Demo-User": uid}


def new_system(client, owner="u-priya", name="Test Claims Model", **extra) -> dict:
    body = {"name": name, "description": "Scores claims for triage.", "purpose": "Prioritise handler work.",
            "business_unit": "Claims", "model_type": "Classifier", **extra}
    r = client.post("/api/systems", json=body, headers=as_user(owner))
    assert r.status_code == 201, r.text
    return r.json()
