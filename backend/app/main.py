"""FastAPI application entry point. Run migrations first: `python -m app.cli migrate`."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from . import logging_config
from .config import get_settings
from .db import session_factory
from .routers import assessments, audit, controls, incidents, policies, reviews, system, systems
from .security import BodySizeLimitMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware
from .services.governance import GovernanceError

log = logging.getLogger("governance.api")


def create_app() -> FastAPI:
    logging_config.configure()
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Personas and the control catalog are reference data: loaded on startup (idempotent).
        from .services.seed import ensure_reference_data
        try:
            with session_factory()() as s:
                ensure_reference_data(s)
        except Exception:  # noqa: BLE001 - the app must still start so /api/health can answer
            log.error("reference_data_load_failed")
        yield

    app = FastAPI(
        lifespan=lifespan, title=settings.app_name, version="1.0.0",
        description=("AI system inventory → risk assessment → control mapping → evidence → review → monitoring, with a "
                     "hash-chained audit trail. Internal workflow tool: not legal advice and not a certification."))
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware, limit_per_minute=settings.rate_limit_per_minute)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["GET", "POST", "PATCH"],
                       allow_headers=["Content-Type", "X-API-Key", "X-Demo-User", "Authorization", "Idempotency-Key"],
                       expose_headers=["X-Export-SHA256", "X-Chain-Head", "X-Chain-Valid", "X-Event-Count"])

    @app.exception_handler(GovernanceError)
    async def governance_handler(request: Request, exc: GovernanceError):
        log.info("request_refused", extra={"path": request.url.path, "status_code": exc.status})
        return JSONResponse({"detail": exc.message, "issues": exc.details}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        errors = [{"loc": [str(x) for x in e.get("loc", [])], "msg": e.get("msg"), "type": e.get("type")}
                  for e in exc.errors()]
        return JSONResponse({"detail": "Validation failed", "errors": errors}, status_code=422)

    @app.exception_handler(IntegrityError)
    async def integrity_handler(request: Request, exc: IntegrityError):
        log.info("integrity_conflict", extra={"path": request.url.path})
        return JSONResponse({"detail": "Conflicts with existing data or a governance constraint"}, status_code=409)

    @app.exception_handler(SQLAlchemyError)
    async def db_handler(request: Request, exc: SQLAlchemyError):
        log.error("database_error", extra={"path": request.url.path})
        return JSONResponse({"detail": "Database error"}, status_code=503)

    @app.exception_handler(Exception)
    async def generic_handler(request: Request, exc: Exception):
        log.error("unhandled_error", extra={"path": request.url.path})
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    for r in (system, systems, assessments, controls, reviews, incidents, policies, audit):
        app.include_router(r.router)
    return app


app = create_app()
