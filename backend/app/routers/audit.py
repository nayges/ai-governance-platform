from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..db import get_session
from ..models import AuditEvent
from ..security import current_actor
from ..services import audit
from ..services.governance import Actor
from .deps import roles

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("/events", summary="Audit trail (newest first), filterable by entity, actor or action")
def events(entity_id: str | None = Query(None, max_length=64), actor_id: str | None = Query(None, max_length=40),
           action: str | None = Query(None, max_length=60), limit: int = Query(100, ge=1, le=1000),
           before_seq: int | None = Query(None, ge=1), session: Session = Depends(get_session),
           _: Actor = Depends(current_actor)):
    stmt = select(AuditEvent).order_by(AuditEvent.seq.desc())
    if entity_id:
        stmt = stmt.where(AuditEvent.entity_id == entity_id)
    if actor_id:
        stmt = stmt.where(AuditEvent.actor_id == actor_id)
    if action:
        stmt = stmt.where(AuditEvent.action == action)
    if before_seq:
        stmt = stmt.where(AuditEvent.seq < before_seq)
    return [audit.as_dict(e) for e in session.scalars(stmt.limit(limit))]


@router.get("/verify", summary="Recompute the hash chain and report the first broken link")
def verify(session: Session = Depends(get_session), _: Actor = Depends(current_actor)):
    return audit.verify(session)


@router.get("/export", summary="Export the audit chain as JSON Lines or CSV with a manifest (auditor or admin)")
def export(format: str = Query("jsonl", pattern="^(jsonl|csv)$"), start: date | None = None, end: date | None = None,
           session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
           actor: Actor = Depends(roles("auditor", "admin"))):
    key = settings.audit_export_signing_key.get_secret_value() if settings.audit_export_signing_key else None
    body, manifest = audit.export(session, format, start, end, key)
    audit.record(session, actor, "audit.exported", "audit_log", manifest["chain_head_hash"][:16],
                 {"format": format, "events": manifest["events"], "export_sha256": manifest["export_sha256"]})
    session.commit()
    media = "text/csv" if format == "csv" else "application/x-ndjson"
    headers = {"Content-Disposition": f'attachment; filename="audit-export.{format}"',
               "X-Export-SHA256": manifest["export_sha256"], "X-Chain-Head": manifest["chain_head_hash"],
               "X-Chain-Valid": str(manifest["chain_valid"]).lower(), "X-Event-Count": str(manifest["events"])}
    if manifest["signature"]:
        headers["X-Export-Signature"] = manifest["signature"]
    return Response(body, media_type=media, headers=headers)


@router.get("/export/manifest", summary="Manifest for an export with the same parameters (hashes, counts, signature)")
def export_manifest(format: str = Query("jsonl", pattern="^(jsonl|csv)$"), start: date | None = None,
                    end: date | None = None, session: Session = Depends(get_session),
                    settings: Settings = Depends(get_settings), _: Actor = Depends(roles("auditor", "admin"))):
    key = settings.audit_export_signing_key.get_secret_value() if settings.audit_export_signing_key else None
    return audit.export(session, format, start, end, key)[1]
