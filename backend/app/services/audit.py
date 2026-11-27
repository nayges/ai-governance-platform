"""Append-only, hash-chained audit log.

hash_n = SHA-256(canonical_json({seq, occurred_at, actor_id, actor_role, action, entity_type, entity_id, details, prev_hash}))
with prev_hash_1 = 64 × "0". Appends take a transaction-scoped advisory lock so the chain stays linear under
concurrency. The table additionally has a trigger that rejects UPDATE and DELETE.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
from datetime import date, datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models import AuditEvent

GENESIS = "0" * 64
LOCK_ID = 917_311


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


def compute_hash(ev: dict) -> str:
    body = {k: ev[k] for k in ("seq", "occurred_at", "actor_id", "actor_role", "action", "entity_type", "entity_id",
                               "details", "prev_hash")}
    return hashlib.sha256(canonical(body).encode()).hexdigest()


def as_dict(e: AuditEvent) -> dict:
    return {"seq": e.seq, "occurred_at": _ts(e.occurred_at), "actor_id": e.actor_id, "actor_role": e.actor_role,
            "action": e.action, "entity_type": e.entity_type, "entity_id": e.entity_id, "details": e.details,
            "prev_hash": e.prev_hash, "hash": e.hash}


def record(session: Session, actor, action: str, entity_type: str, entity_id: str, details: dict | None = None) -> AuditEvent:
    """Append one event in the caller's transaction (committed or rolled back together with the change)."""
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK_ID})
    last = session.execute(select(AuditEvent.seq, AuditEvent.hash).order_by(AuditEvent.seq.desc()).limit(1)).first()
    seq, prev = (last[0] + 1, last[1]) if last else (1, GENESIS)
    now = datetime.now(timezone.utc)
    clean = json.loads(canonical(details or {}))
    ev = {"seq": seq, "occurred_at": _ts(now), "actor_id": actor.id, "actor_role": actor.role, "action": action,
          "entity_type": entity_type, "entity_id": str(entity_id), "details": clean, "prev_hash": prev}
    row = AuditEvent(seq=seq, occurred_at=now, actor_id=actor.id, actor_role=actor.role, action=action,
                     entity_type=entity_type, entity_id=str(entity_id), details=clean, prev_hash=prev,
                     hash=compute_hash(ev))
    session.add(row)
    session.flush()
    return row


def verify_events(events: list[dict]) -> dict:
    prev, checked = GENESIS, 0
    for i, ev in enumerate(events):
        if ev["seq"] != i + 1:
            return {"valid": False, "checked": checked, "first_invalid_seq": ev["seq"], "reason": "sequence gap"}
        if ev["prev_hash"] != prev:
            return {"valid": False, "checked": checked, "first_invalid_seq": ev["seq"], "reason": "prev_hash does not match"}
        if compute_hash(ev) != ev["hash"]:
            return {"valid": False, "checked": checked, "first_invalid_seq": ev["seq"], "reason": "content hash mismatch"}
        prev, checked = ev["hash"], checked + 1
    return {"valid": True, "checked": checked, "first_invalid_seq": None, "reason": None, "head_hash": prev}


def verify(session: Session) -> dict:
    events = [as_dict(e) for e in session.scalars(select(AuditEvent).order_by(AuditEvent.seq))]
    out = verify_events(events)
    out["events"] = len(events)
    out["head_hash"] = events[-1]["hash"] if events else GENESIS
    out["verified_at"] = _ts(datetime.now(timezone.utc))
    out["method"] = ("Recomputes SHA-256 over each event's canonical JSON including the previous hash; detects edits, "
                     "deletions and reordering inside the chain. Anchor the head hash externally (e.g. keep each export) "
                     "to also detect a rewrite of the whole chain.")
    return out


def _csv_safe(v) -> str:
    s = v if isinstance(v, str) else canonical(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def export(session: Session, fmt: str, start: date | None, end: date | None, signing_key: str | None) -> tuple[str, dict]:
    """Full chain export (or a date window) + manifest. The whole chain is always verified first."""
    all_events = [as_dict(e) for e in session.scalars(select(AuditEvent).order_by(AuditEvent.seq))]
    chain = verify_events(all_events)
    rows = [e for e in all_events
            if (start is None or e["occurred_at"][:10] >= start.isoformat())
            and (end is None or e["occurred_at"][:10] <= end.isoformat())]
    if fmt == "csv":
        buf = io.StringIO()
        cols = ["seq", "occurred_at", "actor_id", "actor_role", "action", "entity_type", "entity_id", "details",
                "prev_hash", "hash"]
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(cols)
        for e in rows:
            w.writerow([_csv_safe(e[c]) if c == "details" or isinstance(e[c], str) else e[c] for c in cols])
        body = buf.getvalue()
    else:
        body = "".join(canonical(e) + "\n" for e in rows)
    digest = hashlib.sha256(body.encode()).hexdigest()
    manifest = {"format": fmt, "events": len(rows), "first_seq": rows[0]["seq"] if rows else None,
                "last_seq": rows[-1]["seq"] if rows else None, "chain_valid": chain["valid"],
                "chain_head_hash": all_events[-1]["hash"] if all_events else GENESIS,
                "export_sha256": digest, "generated_at": _ts(datetime.now(timezone.utc)),
                "signature": None, "signature_alg": None}
    if signing_key:
        manifest["signature"] = hmac.new(signing_key.encode(), digest.encode(), hashlib.sha256).hexdigest()
        manifest["signature_alg"] = "HMAC-SHA256(export_sha256)"
    return body, manifest
