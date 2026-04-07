"""Pydantic v2 schemas for investigation steps and evidence."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from incidentiq.db.models import StepType


class InvestigationStepResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    incident_id: uuid.UUID
    step_number: int
    step_type: StepType
    content: str
    tool_used: str | None
    tool_input: dict[str, Any] | None
    tool_output: str | None
    tokens_used: int | None
    created_at: datetime


class EvidenceItemCreate(BaseModel):
    source: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=1)
    evidence_type: str = "generic"
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceItemResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    incident_id: uuid.UUID
    source: str
    content: str
    evidence_type: str
    relevance_score: float | None
    metadata: dict[str, Any] = Field(alias="metadata_")
    created_at: datetime


class InvestigationSummary(BaseModel):
    incident_id: uuid.UUID
    total_steps: int
    total_tokens_used: int
    evidence_count: int
    hypothesis_count: int
    top_hypothesis_confidence: float | None
    status: str
