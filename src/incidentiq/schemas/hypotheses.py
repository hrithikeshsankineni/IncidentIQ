"""Pydantic v2 schemas for hypotheses."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from incidentiq.db.models import HypothesisStatus


class HypothesisCreate(BaseModel):
    description: str = Field(..., min_length=10)
    rationale: str = Field(..., min_length=10)
    confidence_score: float = Field(0.0, ge=0.0, le=1.0)


class HypothesisUpdate(BaseModel):
    confidence_score: float | None = Field(None, ge=0.0, le=1.0)
    status: HypothesisStatus | None = None
    supporting_evidence_ids: list[str] | None = None
    refuting_evidence_ids: list[str] | None = None


class HypothesisResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    incident_id: uuid.UUID
    description: str
    rationale: str
    confidence_score: float
    status: HypothesisStatus
    supporting_evidence_ids: list[str]
    refuting_evidence_ids: list[str]
    created_at: datetime
    updated_at: datetime


class HypothesisRankResponse(BaseModel):
    hypotheses: list[HypothesisResponse]
    ranked_by: str = "confidence_score"
