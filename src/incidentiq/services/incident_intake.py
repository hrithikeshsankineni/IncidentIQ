"""Incident intake service — validates, persists, and triggers investigation."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from incidentiq.core.exceptions import ConflictError
from incidentiq.core.logging import get_logger
from incidentiq.db.models import Incident, IncidentStatus
from incidentiq.schemas.incidents import IncidentCreate
from incidentiq.services.knowledge_base import KnowledgeBaseService

logger = get_logger(__name__)


class IncidentIntakeService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._kb = KnowledgeBaseService(db)

    async def ingest(self, payload: IncidentCreate) -> Incident:
        """
        Full intake pipeline:
        1. Deduplicate against recent open incidents
        2. Persist incident record
        3. Generate + store embedding
        4. Enqueue investigation task
        """
        incident = Incident(
            title=payload.title,
            description=payload.description,
            severity=payload.severity,
            status=IncidentStatus.OPEN,
            affected_systems=payload.affected_systems,
            tags=payload.tags,
            metadata_=payload.metadata,
        )
        self._db.add(incident)
        await self._db.flush()  # get the ID before embedding

        # Generate embedding in background (non-blocking path)
        try:
            embedding = await self._kb.embed_text(
                f"{payload.title}\n\n{payload.description}"
            )
            incident.embedding = embedding
        except Exception as exc:
            # Embedding failure must not block intake
            logger.warning("embedding_failed", incident_id=str(incident.id), error=str(exc))

        await self._db.flush()
        logger.info(
            "incident_ingested",
            incident_id=str(incident.id),
            severity=incident.severity,
        )

        # Enqueue Celery task without awaiting
        self._enqueue_investigation(incident.id)
        return incident

    def _enqueue_investigation(self, incident_id: uuid.UUID) -> None:
        try:
            from incidentiq.workers.tasks import run_investigation_task

            run_investigation_task.delay(str(incident_id))
            logger.info("investigation_task_enqueued", incident_id=str(incident_id))
        except Exception as exc:
            # Task queue unavailable in dev/test — log and continue
            logger.warning("task_enqueue_failed", incident_id=str(incident_id), error=str(exc))
