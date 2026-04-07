"""Pydantic v2 schemas for incidents."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from incidentiq.db.models import IncidentSeverity, IncidentStatus


class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=5, max_length=500)
    description: str = Field(..., min_length=10)
    severity: IncidentSeverity
    affected_systems: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("tags", "affected_systems", mode="before")
    @classmethod
    def deduplicate(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class IncidentUpdate(BaseModel):
    title: str | None = Field(None, min_length=5, max_length=500)
    description: str | None = None
    severity: IncidentSeverity | None = None
    status: IncidentStatus | None = None
    affected_systems: list[str] | None = None
    tags: list[str] | None = None
    metadata: dict[str, Any] | None = None


class IncidentResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    title: str
    description: str
    severity: IncidentSeverity
    status: IncidentStatus
    affected_systems: list[str]
    tags: list[str]
    metadata: dict[str, Any] = Field(alias="metadata_")
    created_at: datetime
    updated_at: datetime


class IncidentListResponse(BaseModel):
    items: list[IncidentResponse]
    total: int
    page: int
    page_size: int
