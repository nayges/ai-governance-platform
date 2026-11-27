"""Idempotency-Key support for create endpoints: same key + same body → stored response; different body → 422."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..models import IdempotencyKey
from .governance import GovernanceError


def run(session: Session, actor_id: str, key: str | None, endpoint: str, body: dict, fn: Callable[[], object],
        status_code: int = 201):
    """`fn` performs the change WITHOUT committing; the change and the stored response commit together."""
    if not key:
        payload = jsonable_encoder(fn())
        session.commit()
        return JSONResponse(payload, status_code=status_code)
    if len(key) > 100:
        raise GovernanceError(422, "Idempotency-Key must be at most 100 characters")
    h = hashlib.sha256(json.dumps(jsonable_encoder(body), sort_keys=True).encode()).hexdigest()
    prior = session.get(IdempotencyKey, (actor_id, key))
    if prior is not None:
        if prior.endpoint != endpoint or prior.request_hash != h:
            raise GovernanceError(422, "Idempotency-Key was already used with a different request")
        return JSONResponse(prior.response, status_code=prior.status_code, headers={"Idempotent-Replay": "true"})
    payload = jsonable_encoder(fn())
    session.add(IdempotencyKey(actor_id=actor_id, key=key, endpoint=endpoint, request_hash=h,
                               status_code=status_code, response=payload))
    session.commit()
    return JSONResponse(payload, status_code=status_code)
