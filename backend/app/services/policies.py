"""Policy templates (Markdown with {{placeholders}}) rendered for one AI system. Templates are not legal advice."""
from __future__ import annotations

import re
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import AISystem, Incident
from . import catalog, governance

PLACEHOLDER = re.compile(r"\{\{\s*([a-z_.]+)\s*\}\}")
KEY_RE = re.compile(r"^[a-z0-9-]{3,60}$")


def _parse(text: str) -> tuple[dict, str]:
    meta = {}
    if text.startswith("---\n"):
        head, _, body = text[4:].partition("\n---\n")
        for line in head.splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip()
        return meta, body
    return meta, text


def list_templates() -> list[dict]:
    out = []
    for p in sorted((catalog.data_dir() / "policies").glob("*.md")):
        meta, body = _parse(p.read_text(encoding="utf-8"))
        out.append({"key": p.stem, "title": meta.get("title", p.stem), "description": meta.get("description", ""),
                    "placeholders": sorted(set(PLACEHOLDER.findall(body)))})
    return out


def template_body(key: str) -> str:
    if not KEY_RE.match(key):
        raise governance.GovernanceError(404, "Unknown policy template")
    p = catalog.data_dir() / "policies" / f"{key}.md"
    if not p.is_file():
        raise governance.GovernanceError(404, "Unknown policy template")
    return _parse(p.read_text(encoding="utf-8"))[1]


def render(session: Session, settings: Settings, key: str, system: AISystem, today: date) -> dict:
    body = template_body(key)
    latest = governance.latest_submitted(session, system.id)
    rows = governance.control_rows(session, system, today)
    controls = "\n".join(
        f"- **{r['sc'].control_id}** {r['control'].title} — status: {r['sc'].status.replace('_', ' ')}; "
        f"evidence: {'complete' if r['evidence_complete'] else 'missing ' + ', '.join(r['missing_types'])}"
        for r in rows if r["sc"].reasons) or "- No controls mapped yet (submit the risk assessment first)."
    open_inc = session.scalars(select(Incident).where(Incident.system_id == system.id, Incident.status != "resolved")).all()
    values = {
        "organisation": catalog.scenario().get("organisation", "[organisation]"),
        "generated_on": today.isoformat(),
        "system.name": system.name, "system.ref": system.ref, "system.purpose": system.purpose,
        "system.description": system.description, "system.owner": system.owner.name,
        "system.business_unit": system.business_unit,
        "system.tier": system.risk_tier or "not assessed",
        "system.score": str(system.risk_score) if system.risk_score is not None else "n/a",
        "system.next_review_due": system.next_review_due.isoformat() if system.next_review_due else "not scheduled",
        "assessment.version": latest.questionnaire_version if latest else "n/a",
        "review_cadence_days": str(settings.cadence_days(system.risk_tier)),
        "controls_list": controls,
        "open_incidents": ", ".join(f"{i.ref} ({i.severity})" for i in open_inc) or "none",
    }
    unresolved: list[str] = []

    def sub(m: re.Match) -> str:
        k = m.group(1)
        if k in values:
            return values[k]
        unresolved.append(k)
        return f"[{k}]"

    md = PLACEHOLDER.sub(sub, body)
    return {"key": key, "system_id": system.id, "markdown": md, "unresolved_placeholders": unresolved,
            "disclaimer": "Template output for internal policy drafting. Not legal advice and not a certification."}
