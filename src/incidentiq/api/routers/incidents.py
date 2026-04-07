"""Incident CRUD + intake router."""

import uuid

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from incidentiq.api.deps import DBSession
from incidentiq.core.exceptions import NotFoundError
from incidentiq.core.logging import get_logger
from incidentiq.db.models import Incident, IncidentStatus
from incidentiq.schemas.incidents import (
    IncidentCreate,
    IncidentListResponse,
    IncidentResponse,
    IncidentUpdate,
)
from incidentiq.services.incident_intake import IncidentIntakeService

router = APIRouter(prefix="/incidents", tags=["incidents"])
logger = get_logger(__name__)


@router.post("/", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
async def create_incident(payload: IncidentCreate, db: DBSession) -> IncidentResponse:
    """Ingest a new incident and trigger investigation."""
    svc = IncidentIntakeService(db)
    incident = await svc.ingest(payload)
    logger.info("incident_created", incident_id=str(incident.id), severity=incident.severity)
    return IncidentResponse.model_validate(incident)


@router.get("/", response_model=IncidentListResponse)
async def list_incidents(
    db: DBSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: IncidentStatus | None = None,
) -> IncidentListResponse:
    """List incidents with pagination."""
    offset = (page - 1) * page_size
    stmt = select(Incident).order_by(Incident.created_at.desc())
    count_stmt = select(func.count()).select_from(Incident)

    if status is not None:
        stmt = stmt.where(Incident.status == status)
        count_stmt = count_stmt.where(Incident.status == status)

    total_result = await db.execute(count_stmt)
    total = total_result.scalar_one()

    result = await db.execute(stmt.offset(offset).limit(page_size))
    incidents = result.scalars().all()

    return IncidentListResponse(
        items=[IncidentResponse.model_validate(i) for i in incidents],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{incident_id}", response_model=IncidentResponse)
async def get_incident(incident_id: uuid.UUID, db: DBSession) -> IncidentResponse:
    """Get a single incident by ID."""
    result = await db.execute(select(Incident).where(Incident.id == incident_id))
    incident = result.scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return IncidentResponse.model_validate(incident)


@router.patch("/{incident_id}", response_model=IncidentResponse)
async def update_incident(
    incident_id: uuid.UUID, payload: IncidentUpdate, db: DBSession
) -> IncidentResponse:
    """Partial update an incident."""
    result = await db.execute(select(Incident).where(Incident.id == incident_id))
    incident = result.scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    update_data = payload.model_dump(exclude_none=True)
    for field, value in update_data.items():
        setattr(incident, field, value)

    await db.flush()
    await db.refresh(incident)
    return IncidentResponse.model_validate(incident)


@router.delete("/{incident_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_incident(incident_id: uuid.UUID, db: DBSession) -> None:
    """Delete an incident (soft-delete in production — extend as needed)."""
    result = await db.execute(select(Incident).where(Incident.id == incident_id))
    incident = result.scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    await db.delete(incident)
