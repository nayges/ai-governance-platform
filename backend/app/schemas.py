"""Typed API contracts (Pydantic v2)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Text = Field(min_length=3, max_length=2000)


class StrictIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    email: str
    role: str
    title: str | None


class SystemCreate(StrictIn):
    name: str = Field(min_length=3, max_length=120)
    description: str = Text
    purpose: str = Text
    business_unit: str = Field(min_length=2, max_length=80)
    model_type: str = Field(min_length=2, max_length=80)
    vendor: str | None = Field(default=None, max_length=120)
    owner_id: str | None = Field(default=None, max_length=40)
    deployment_status: Literal["proposed", "development", "production", "retired"] = "proposed"


class SystemUpdate(StrictIn):
    description: str | None = Field(default=None, min_length=3, max_length=2000)
    purpose: str | None = Field(default=None, min_length=3, max_length=2000)
    business_unit: str | None = Field(default=None, min_length=2, max_length=80)
    model_type: str | None = Field(default=None, min_length=2, max_length=80)
    vendor: str | None = Field(default=None, max_length=120)
    deployment_status: Literal["proposed", "development", "production", "retired"] | None = None


class SystemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    ref: str
    name: str
    description: str
    purpose: str
    business_unit: str
    owner_id: str
    owner: UserOut
    vendor: str | None
    model_type: str
    deployment_status: str
    approval_status: str
    risk_tier: str | None
    risk_score: Decimal | None
    last_approved_at: datetime | None
    next_review_due: date | None
    created_at: datetime
    updated_at: datetime


class AssessmentIn(StrictIn):
    system_id: str = Field(max_length=36)
    answers: dict[str, str] = Field(max_length=50)
    submit: bool = False


class ScorePreviewIn(StrictIn):
    answers: dict[str, str] = Field(max_length=50)


class AssessmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    system_id: str
    questionnaire_version: str
    status: str
    answers: dict
    answered_count: int
    question_count: int
    score: Decimal | None
    tier: str | None
    breakdown: dict | None
    created_by: str
    submitted_by: str | None
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class RiskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    system_id: str
    key: str
    title: str
    category: str
    likelihood: int
    impact: int
    inherent_score: int
    residual_score: Decimal
    mitigating_controls: list
    triggered_by: list
    status: str
    source: str
    accepted_by: str | None
    acceptance_rationale: str | None


class RiskAcceptIn(StrictIn):
    rationale: str = Field(min_length=20, max_length=2000)


class ControlOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    description: str
    category: str
    required_for_tiers: list
    evidence_types: list
    references: list


class ControlUpdateIn(StrictIn):
    status: Literal["planned", "implemented", "not_applicable"]
    justification: str | None = Field(default=None, max_length=2000)


class EvidenceIn(StrictIn):
    system_control_id: str = Field(max_length=36)
    evidence_type: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=3, max_length=200)
    location: str = Field(min_length=3, max_length=500)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    valid_until: date | None = None

    @field_validator("location")
    @classmethod
    def safe_location(cls, v: str) -> str:
        if v.lower().startswith(("javascript:", "data:", "vbscript:", "file:")):
            raise ValueError("location must be an https URL or a document reference")
        if "://" in v and not v.lower().startswith("https://"):
            raise ValueError("only https:// URLs are allowed")
        return v


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    system_control_id: str
    evidence_type: str
    title: str
    location: str
    sha256: str | None
    valid_until: date | None
    status: str
    submitted_by: str
    reviewed_by: str | None
    review_note: str | None
    reviewed_at: datetime | None
    created_at: datetime


class EvidenceDecisionIn(StrictIn):
    note: str | None = Field(default=None, max_length=2000)


class ReviewIn(StrictIn):
    system_id: str = Field(max_length=36)
    kind: Literal["initial", "periodic", "change"] = "initial"


class DecisionIn(StrictIn):
    note: str | None = Field(default=None, max_length=2000)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    system_id: str
    kind: str
    status: str
    due_date: date
    requested_by: str
    decided_by: str | None
    decided_at: datetime | None
    decision_note: str | None
    gate_snapshot: dict | None
    created_at: datetime


class IncidentIn(StrictIn):
    system_id: str = Field(max_length=36)
    severity: Literal["low", "medium", "high", "critical"]
    title: str = Field(min_length=3, max_length=200)
    description: str = Text
    occurred_at: datetime

    @field_validator("occurred_at")
    @classmethod
    def tz_aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("occurred_at must include a time zone offset")
        return v


class IncidentStatusIn(StrictIn):
    status: Literal["investigating", "resolved"]
    resolution: str | None = Field(default=None, max_length=2000)


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    ref: str
    system_id: str
    severity: str
    title: str
    description: str
    status: str
    occurred_at: datetime
    reported_by: str
    resolved_by: str | None
    resolved_at: datetime | None
    resolution: str | None
    created_at: datetime
