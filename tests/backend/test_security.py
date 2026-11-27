"""Authentication modes, OIDC adapter, headers and limits."""
import json
import time

import httpx
import jwt
import pytest
from conftest import as_user
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.config import get_settings
from app.services import oidc

ISS, AUD = "https://idp.example/realms/demo", "governance-api"


def _client(monkeypatch, **env):
    monkeypatch.setenv("APP_MODE", "production")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    from app.main import create_app
    return TestClient(create_app())


def test_demo_requires_persona_header(client):
    r = client.get("/api/systems")
    assert r.status_code == 401 and "X-Demo-User" in r.json()["detail"]
    assert client.get("/api/systems", headers=as_user("u-nobody")).status_code == 401
    assert client.get("/api/health").status_code == 200


def test_production_api_keys(clean_db, monkeypatch):
    keys = "u-avery:admin-key-0123456789abcdef,u-jordan:auditor-key-0123456789ab"
    with _client(monkeypatch, USER_API_KEYS=keys) as c:
        assert c.get("/api/systems", headers=as_user("u-avery")).status_code == 401   # demo header ignored
        assert c.get("/api/systems", headers={"X-API-Key": "wrong-key-xxxxxxxxxxxx"}).status_code == 401
        assert c.get("/api/me", headers={"X-API-Key": "auditor-key-0123456789ab"}).json()["role"] == "auditor"
        assert c.post("/api/demo/seed", headers={"X-API-Key": "admin-key-0123456789abcdef"}).status_code == 403
        assert c.get("/api/meta").json()["personas"] == []
    get_settings.cache_clear()


def test_production_without_credentials_config_fails_closed(clean_db, monkeypatch):
    monkeypatch.delenv("USER_API_KEYS", raising=False)
    with _client(monkeypatch) as c:
        assert c.get("/api/systems", headers={"X-API-Key": "anything-at-all-123"}).status_code == 503
    get_settings.cache_clear()


@pytest.fixture
def idp():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update({"kid": "k1", "use": "sig", "alg": "RS256"})
    state = {"fail": False, "calls": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        if state["fail"]:
            return httpx.Response(503)
        return httpx.Response(200, json={"keys": [jwk]})

    oidc.set_transport(httpx.MockTransport(handler))

    def token(**claims):
        now = int(time.time())
        body = {"iss": ISS, "aud": AUD, "iat": now, "exp": now + 300, "email": "sofia.alvarez@lumenridge.example", **claims}
        return jwt.encode(body, key, algorithm="RS256", headers={"kid": "k1"})

    yield token, state
    oidc.set_transport(None)


def test_oidc_adapter(clean_db, monkeypatch, idp):
    token, state = idp
    env = {"OIDC_ISSUER": ISS, "OIDC_AUDIENCE": AUD, "OIDC_JWKS_URL": "https://idp.example/jwks"}
    monkeypatch.delenv("USER_API_KEYS", raising=False)
    with _client(monkeypatch, **env) as c:
        me = c.get("/api/me", headers={"Authorization": f"Bearer {token()}"})
        assert me.status_code == 200 and me.json()["id"] == "u-sofia" and me.json()["role"] == "reviewer"
        # role claims in the token are ignored: roles come from the platform's user table
        assert c.get("/api/me", headers={"Authorization": f"Bearer {token(roles=['admin'])}"}).json()["role"] == "reviewer"
        for bad in (token(aud="other"), token(iss="https://evil.example"), token(exp=int(time.time()) - 120),
                    token(email="stranger@example.com"), "not-a-jwt"):
            assert c.get("/api/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401
        assert state["calls"] == 1                       # JWKS cached
        state["fail"] = True
        oidc._cache.fetched_at = 0                       # force refresh → outage → bounded retries → 401
        r = c.get("/api/me", headers={"Authorization": f"Bearer {token()}"})
        assert r.status_code == 401 and "JWKS unavailable" in r.json()["detail"]
        assert state["calls"] == 4
    get_settings.cache_clear()


def test_security_headers_and_body_limit(client):
    r = client.get("/api/health")
    assert r.headers["x-frame-options"] == "DENY" and "default-src 'none'" in r.headers["content-security-policy"]
    big = client.post("/api/systems", content=b"x" * 1_100_000,
                      headers={**as_user("u-priya"), "Content-Type": "application/json"})
    assert big.status_code == 413


def test_validation_errors_do_not_echo_input(client):
    secret = "SECRET-VALUE-123"
    r = client.post("/api/systems", json={"name": secret, "description": 5}, headers=as_user("u-priya"))
    assert r.status_code == 422 and secret not in r.text
