"""Celery task definitions."""

import asyncio
import uuid

from celery import Celery
from celery.utils.log import get_task_logger

from incidentiq.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "incidentiq",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["incidentiq.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "incidentiq.workers.tasks.run_investigation_task": {"queue": "investigations"},
        "incidentiq.workers.tasks.generate_hypotheses_task": {"queue": "hypotheses"},
        "incidentiq.workers.tasks.embed_incident_task": {"queue": "embeddings"},
    },
)

logger = get_task_logger(__name__)


def _run_async(coro: object) -> object:
    """Run an async coroutine from a sync Celery task."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)  # type: ignore[arg-type]
    finally:
        loop.close()


@celery_app.task(
    bind=True,
    name="incidentiq.workers.tasks.run_investigation_task",
    max_retries=3,
    default_retry_delay=30,
    soft_time_limit=600,
    time_limit=660,
)
def run_investigation_task(self: object, incident_id: str) -> dict[str, str]:  # type: ignore[misc]
    """Run a full investigation for the given incident ID."""
    logger.info(f"Starting investigation for incident {incident_id}")

    async def _run() -> dict[str, str]:
        from incidentiq.db.session import get_session_factory
        from incidentiq.services.investigation_agent import InvestigationAgentService

        factory = get_session_factory()
        async with factory() as db:
            svc = InvestigationAgentService(db)
            await svc.run(uuid.UUID(incident_id))
            await db.commit()
        return {"status": "completed", "incident_id": incident_id}

    try:
        return _run_async(_run())  # type: ignore[return-value]
    except Exception as exc:
        logger.error(f"Investigation failed for {incident_id}: {exc}")
        raise self.retry(exc=exc)  # type: ignore[attr-defined]


@celery_app.task(
    name="incidentiq.workers.tasks.generate_hypotheses_task",
    max_retries=2,
    default_retry_delay=15,
)
def generate_hypotheses_task(incident_id: str) -> dict[str, object]:
    """Generate hypotheses for an incident."""
    logger.info(f"Generating hypotheses for incident {incident_id}")

    async def _run() -> dict[str, object]:
        from incidentiq.db.session import get_session_factory
        from incidentiq.services.hypothesis_engine import HypothesisEngine

        factory = get_session_factory()
        async with factory() as db:
            engine = HypothesisEngine(db)
            hypotheses = await engine.generate(uuid.UUID(incident_id))
            await db.commit()
        return {"status": "completed", "hypothesis_count": len(hypotheses)}

    return _run_async(_run())  # type: ignore[return-value]


@celery_app.task(name="incidentiq.workers.tasks.embed_incident_task")
def embed_incident_task(incident_id: str) -> dict[str, str]:
    """(Re-)generate embedding for an incident."""
    logger.info(f"Generating embedding for incident {incident_id}")

    async def _run() -> dict[str, str]:
        from sqlalchemy import select

        from incidentiq.db.models import Incident
        from incidentiq.db.session import get_session_factory
        from incidentiq.services.knowledge_base import KnowledgeBaseService

        factory = get_session_factory()
        async with factory() as db:
            result = await db.execute(
                select(Incident).where(Incident.id == uuid.UUID(incident_id))
            )
            incident = result.scalar_one_or_none()
            if incident:
                kb = KnowledgeBaseService(db)
                embedding = await kb.embed_text(
                    f"{incident.title}\n\n{incident.description}"
                )
                incident.embedding = embedding
                await db.commit()
        return {"status": "completed", "incident_id": incident_id}

    return _run_async(_run())  # type: ignore[return-value]
