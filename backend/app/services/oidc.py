"""Optional OIDC adapter: validates bearer JWTs (RS256/ES256) against the issuer's JWKS.

The user must already exist (matched by email claim) and be active; roles come from the platform's users table,
never from token claims, so an identity provider cannot escalate privileges here. JWKS fetches use a timeout,
bounded retries and a TTL cache.
"""
from __future__ import annotations

import threading
import time

import httpx
import jwt

from ..config import Settings

ALGORITHMS = ["RS256", "ES256"]


class OIDCError(Exception):
    pass


class JWKSCache:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self.transport = transport
        self.keys: dict[str, jwt.PyJWK] = {}
        self.fetched_at: float | None = None  # None = never fetched (monotonic time can be small after boot)
        self.lock = threading.Lock()

    def _fetch(self, settings: Settings) -> None:
        last = None
        with httpx.Client(timeout=settings.oidc_timeout_s, transport=self.transport) as client:
            for _ in range(3):
                try:
                    r = client.get(settings.oidc_jwks_url)
                    if r.status_code == 200:
                        data = r.json()
                        self.keys = {k["kid"]: jwt.PyJWK(k) for k in data.get("keys", []) if "kid" in k}
                        self.fetched_at = time.monotonic()
                        return
                    last = f"HTTP {r.status_code}"
                    if r.status_code < 500:
                        break
                except (httpx.HTTPError, ValueError) as exc:
                    last = type(exc).__name__
        raise OIDCError(f"JWKS unavailable ({last})")

    def get(self, kid: str, settings: Settings) -> jwt.PyJWK:
        with self.lock:
            stale = self.fetched_at is None or time.monotonic() - self.fetched_at > settings.oidc_jwks_cache_s
            if stale or kid not in self.keys:
                self._fetch(settings)
            if kid not in self.keys:
                raise OIDCError("Unknown signing key")
            return self.keys[kid]


_cache = JWKSCache()


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Test hook: route JWKS fetches through a mock transport."""
    global _cache
    _cache = JWKSCache(transport)


def verify(token: str, settings: Settings) -> dict:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise OIDCError("Malformed token") from exc
    if header.get("alg") not in ALGORITHMS or not header.get("kid"):
        raise OIDCError("Unsupported token algorithm")
    key = _cache.get(header["kid"], settings)
    try:
        claims = jwt.decode(token, key=key.key, algorithms=ALGORITHMS, audience=settings.oidc_audience,
                            issuer=settings.oidc_issuer, options={"require": ["exp", "iat", "iss", "aud"]}, leeway=30)
    except jwt.PyJWTError as exc:
        raise OIDCError(f"Invalid token: {type(exc).__name__}") from exc
    email = claims.get(settings.oidc_email_claim)
    if not isinstance(email, str) or "@" not in email:
        raise OIDCError("Token has no usable email claim")
    return claims
