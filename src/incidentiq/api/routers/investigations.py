"""Investigation lifecycle router."""

import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlalchemy import select

from incidentiq.api.deps import DBSession
from incidentiq.core.logging import get_logger
from incidentiq.db.models import Incident, InvestigationStep
from incidentiq.schemas.investigations import InvestigationStepResponse, InvestigationSummary
from incidentiq.services.investigation_agent import InvestigationAgentService

router = APIRouter(prefix="/incidents/{incident_id}/investigation", tags=["investigations"])
logger = get_logger(__name__)


@router.post("/start", status_code=202)
async def start_investigation(
    incident_id: uuid.UUID,
    db: DBSession,
    background_tasks: BackgroundTasks,
) -> dict[str, str]:
    """Kick off asynchronous investigation for an incident."""
    result = await db.execute(select(Incident).where(Incident.id == incident_id))
    incident = result.scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    # Enqueue via Celery (or run in-process for dev)
    from incidentiq.workers.tasks import run_investigation_task

    background_tasks.add_task(run_investigation_task.delay, str(incident_id))
    logger.info("investigation_enqueued", incident_id=str(incident_id))
    return {"message": "Investigation started", "incident_id": str(incident_id)}


@router.get("/steps", response_model=list[InvestigationStepResponse])
async def get_investigation_steps(
    incident_id: uuid.UUID, db: DBSession
) -> list[InvestigationStepResponse]:
    """Return all investigation steps for an incident."""
    result = await db.execute(
        select(InvestigationStep)
        .where(InvestigationStep.incident_id == incident_id)
        .order_by(InvestigationStep.step_number)
    )
    steps = result.scalars().all()
    return [InvestigationStepResponse.model_validate(s) for s in steps]


@router.get("/summary", response_model=InvestigationSummary)
async def get_investigation_summary(
    incident_id: uuid.UUID, db: DBSession
) -> InvestigationSummary:
    """Aggregate summary of investigation progress."""
    result = await db.execute(select(Incident).where(Incident.id == incident_id))
    incident = result.scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    svc = InvestigationAgentService(db)
    return await svc.get_summary(incident_id)
