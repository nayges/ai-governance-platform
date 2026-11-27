"""ORM models. The schema is created only by Alembic migrations (backend/alembic/versions)."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (JSON, BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric,
                        String, Text, UniqueConstraint, text)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

ROLES = ("admin", "owner", "reviewer", "auditor")
TIERS = ("low", "medium", "high", "unacceptable")


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", ROLES), name="ck_user_role"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[str] = mapped_column(String(20))
    title: Mapped[str | None] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AISystem(Base):
    __tablename__ = "ai_systems"
    __table_args__ = (
        CheckConstraint(_in("deployment_status", ("proposed", "development", "production", "retired")), name="ck_sys_deploy"),
        CheckConstraint(_in("approval_status", ("draft", "assessed", "in_review", "approved", "rejected",
                                                "changes_requested", "suspended")), name="ck_sys_approval"),
        CheckConstraint(f"risk_tier IS NULL OR {_in('risk_tier', TIERS)}", name="ck_sys_tier"),
        CheckConstraint("risk_score IS NULL OR (risk_score >= 0 AND risk_score <= 100)", name="ck_sys_score"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ref: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str] = mapped_column(Text)
    purpose: Mapped[str] = mapped_column(Text)
    business_unit: Mapped[str] = mapped_column(String(80))
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    vendor: Mapped[str | None] = mapped_column(String(120))
    model_type: Mapped[str] = mapped_column(String(80))
    deployment_status: Mapped[str] = mapped_column(String(20), default="proposed")
    approval_status: Mapped[str] = mapped_column(String(20), default="draft")
    risk_tier: Mapped[str | None] = mapped_column(String(20))
    risk_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    last_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_review_due: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    owner: Mapped[User] = relationship(lazy="joined")


class Assessment(Base):
    """A risk questionnaire response. Drafts are editable; submitted assessments are immutable."""
    __tablename__ = "assessments"
    __table_args__ = (
        CheckConstraint(_in("status", ("draft", "submitted")), name="ck_assessment_status"),
        CheckConstraint("answered_count >= 0 AND answered_count <= question_count", name="ck_assessment_counts"),
        CheckConstraint("status = 'draft' OR (submitted_at IS NOT NULL AND score IS NOT NULL AND tier IS NOT NULL)",
                        name="ck_assessment_submitted_complete"),
        Index("uq_assessment_one_draft", "system_id", unique=True, postgresql_where=text("status = 'draft'")),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    system_id: Mapped[str] = mapped_column(ForeignKey("ai_systems.id", ondelete="CASCADE"), index=True)
    questionnaire_version: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    answered_count: Mapped[int] = mapped_column(Integer, default=0)
    question_count: Mapped[int] = mapped_column(Integer)
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    tier: Mapped[str | None] = mapped_column(String(20))
    breakdown: Mapped[dict | None] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    submitted_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Risk(Base):
    __tablename__ = "risks"
    __table_args__ = (
        UniqueConstraint("system_id", "key", name="uq_risk_system_key"),
        CheckConstraint("likelihood BETWEEN 1 AND 5 AND impact BETWEEN 1 AND 5", name="ck_risk_scale"),
        CheckConstraint(_in("status", ("open", "mitigated", "accepted", "closed")), name="ck_risk_status"),
        CheckConstraint(_in("source", ("assessment", "incident", "manual")), name="ck_risk_source"),
        CheckConstraint("status <> 'accepted' OR (accepted_by IS NOT NULL AND acceptance_rationale IS NOT NULL)",
                        name="ck_risk_acceptance"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    system_id: Mapped[str] = mapped_column(ForeignKey("ai_systems.id", ondelete="CASCADE"), index=True)
    assessment_id: Mapped[str | None] = mapped_column(ForeignKey("assessments.id", ondelete="SET NULL"))
    key: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(60))
    likelihood: Mapped[int] = mapped_column(Integer)
    impact: Mapped[int] = mapped_column(Integer)
    inherent_score: Mapped[int] = mapped_column(Integer)
    residual_score: Mapped[Decimal] = mapped_column(Numeric(4, 1))
    mitigating_controls: Mapped[list] = mapped_column(JSON, default=list)
    triggered_by: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="open")
    source: Mapped[str] = mapped_column(String(20), default="assessment")
    accepted_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    acceptance_rationale: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Control(Base):
    """Control catalog entry (loaded from sample-data/controls.json; references are informative only)."""
    __tablename__ = "controls"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(60))
    required_for_tiers: Mapped[list] = mapped_column(JSON, default=list)
    evidence_types: Mapped[list] = mapped_column(JSON, default=list)
    references: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SystemControl(Base):
    """Control mapping: which controls apply to a system, why, and their implementation status."""
    __tablename__ = "system_controls"
    __table_args__ = (
        UniqueConstraint("system_id", "control_id", name="uq_system_control"),
        CheckConstraint(_in("status", ("planned", "implemented", "not_applicable")), name="ck_sc_status"),
        CheckConstraint("status <> 'not_applicable' OR length(coalesce(justification, '')) >= 20", name="ck_sc_na_justified"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    system_id: Mapped[str] = mapped_column(ForeignKey("ai_systems.id", ondelete="CASCADE"), index=True)
    control_id: Mapped[str] = mapped_column(ForeignKey("controls.id"))
    status: Mapped[str] = mapped_column(String(20), default="planned")
    justification: Mapped[str | None] = mapped_column(Text)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    updated_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    control: Mapped[Control] = relationship(lazy="joined")


class Evidence(Base):
    """Evidence register entry. Files are referenced (location + optional SHA-256), not stored."""
    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint(_in("status", ("submitted", "accepted", "rejected")), name="ck_evidence_status"),
        CheckConstraint("sha256 IS NULL OR sha256 ~ '^[0-9a-f]{64}$'", name="ck_evidence_sha256"),
        CheckConstraint("reviewed_by IS NULL OR reviewed_by <> submitted_by", name="ck_evidence_four_eyes"),
        CheckConstraint("status = 'submitted' OR reviewed_by IS NOT NULL", name="ck_evidence_reviewed"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    system_control_id: Mapped[str] = mapped_column(ForeignKey("system_controls.id", ondelete="CASCADE"), index=True)
    evidence_type: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(200))
    location: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str | None] = mapped_column(String(64))
    valid_until: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="submitted")
    submitted_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Review(Base):
    """Approval workflow record (initial, periodic, incident-triggered or change review)."""
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint(_in("kind", ("initial", "periodic", "incident", "change")), name="ck_review_kind"),
        CheckConstraint(_in("status", ("requested", "approved", "rejected", "changes_requested")), name="ck_review_status"),
        CheckConstraint("decided_by IS NULL OR decided_by <> requested_by", name="ck_review_four_eyes"),
        CheckConstraint("status = 'requested' OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)", name="ck_review_decided"),
        Index("uq_review_one_open", "system_id", unique=True, postgresql_where=text("status = 'requested'")),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    system_id: Mapped[str] = mapped_column(ForeignKey("ai_systems.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="requested")
    due_date: Mapped[date] = mapped_column(Date)
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)
    gate_snapshot: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    system: Mapped[AISystem] = relationship(lazy="joined")


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(_in("severity", ("low", "medium", "high", "critical")), name="ck_incident_severity"),
        CheckConstraint(_in("status", ("open", "investigating", "resolved")), name="ck_incident_status"),
        CheckConstraint("status <> 'resolved' OR (resolved_at IS NOT NULL AND length(coalesce(resolution, '')) >= 10)",
                        name="ck_incident_resolution"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    ref: Mapped[str] = mapped_column(String(20), unique=True)
    system_id: Mapped[str] = mapped_column(ForeignKey("ai_systems.id", ondelete="CASCADE"), index=True)
    severity: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reported_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    system: Mapped[AISystem] = relationship(lazy="joined")


class AuditEvent(Base):
    """Append-only, hash-chained audit log. UPDATE/DELETE are blocked by a database trigger (see migration)."""
    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint("hash ~ '^[0-9a-f]{64}$' AND prev_hash ~ '^[0-9a-f]{64}$'", name="ck_audit_hash_format"),
        Index("ix_audit_entity", "entity_type", "entity_id"),
    )
    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[str] = mapped_column(String(40))
    actor_role: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    actor_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(120))
    request_hash: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int] = mapped_column(Integer)
    response: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
