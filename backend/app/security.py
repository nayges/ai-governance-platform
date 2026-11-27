"""Security middleware and authentication: rate limiting, headers, body limit, demo personas, API keys, OIDC."""
from __future__ import annotations

import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, Header, HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .config import Settings, get_settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Sliding-window, per-client-IP limiter (in-memory; suitable for a single instance)."""

    def __init__(self, app, limit_per_minute: int):
        super().__init__(app)
        self.limit = limit_per_minute
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    async def dispatch(self, request: Request, call_next):
        if not request.url.path.startswith("/api") or request.url.path == "/api/health":
            return await call_next(request)
        key = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.limit:
                retry = int(60 - (now - q[0])) + 1
                return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429, headers={"Retry-After": str(retry)})
            q.append(now)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        response.headers.setdefault("Cache-Control", "no-store")
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_bytes: int):
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(self, request: Request, call_next):
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > self.max_bytes:
            return JSONResponse({"detail": "Request body too large"}, status_code=413)
        return await call_next(request)


from sqlalchemy.orm import Session  # noqa: E402

from .db import get_session  # noqa: E402
from .models import User  # noqa: E402
from .services import oidc  # noqa: E402
from .services.governance import Actor  # noqa: E402


def _parse_keys(settings: Settings) -> list[tuple[str, str]]:
    raw = settings.user_api_keys.get_secret_value() if settings.user_api_keys else ""
    pairs = []
    for item in raw.split(","):
        uid, _, key = item.strip().partition(":")
        if uid and len(key) >= 16:
            pairs.append((uid, key))
    return pairs


def _active_user(session: Session, user: User | None) -> Actor:
    if user is None or not user.active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown or inactive user")
    return Actor(user.id, user.name, user.role)


def current_actor(request: Request, x_demo_user: str | None = Header(default=None),
                  x_api_key: str | None = Header(default=None), authorization: str | None = Header(default=None),
                  settings: Settings = Depends(get_settings), session: Session = Depends(get_session)) -> Actor:
    """Resolve the caller. Demo: a seeded FICTIONAL persona named in X-Demo-User. Production: OIDC bearer or API key."""
    if settings.app_mode == "demo":
        if not x_demo_user:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                                "Demo mode: choose a persona with the X-Demo-User header (e.g. u-avery). See GET /api/meta.")
        return _active_user(session, session.get(User, x_demo_user[:40]))
    if authorization and authorization.lower().startswith("bearer ") and settings.oidc_enabled:
        try:
            claims = oidc.verify(authorization[7:].strip(), settings)
        except oidc.OIDCError as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc), headers={"WWW-Authenticate": "Bearer"}) from exc
        email = claims[settings.oidc_email_claim].lower()
        from sqlalchemy import func, select
        return _active_user(session, session.scalar(select(User).where(func.lower(User.email) == email)))
    keys = _parse_keys(settings)
    if not keys and not settings.oidc_enabled:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Server misconfigured: production mode needs USER_API_KEYS or OIDC settings")
    if not x_api_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing credentials", headers={"WWW-Authenticate": "ApiKey"})
    match = None
    for uid, key in keys:  # compare against every key to keep timing independent of position
        if secrets.compare_digest(x_api_key.encode(), key.encode()):
            match = uid
    if match is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key", headers={"WWW-Authenticate": "ApiKey"})
    return _active_user(session, session.get(User, match))
