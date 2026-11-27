"""Shared router dependencies."""
from datetime import date

from fastapi import Depends

from ..security import current_actor
from ..services.governance import Actor, GovernanceError


def today() -> date:
    return date.today()


def roles(*allowed: str):
    def dep(actor: Actor = Depends(current_actor)) -> Actor:
        if actor.role not in allowed:
            raise GovernanceError(403, f"Role '{actor.role}' may not perform this action")
        return actor
    return dep


ANY = ("admin", "owner", "reviewer", "auditor")
