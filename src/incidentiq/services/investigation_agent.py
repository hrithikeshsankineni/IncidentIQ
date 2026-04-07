"""Investigation agent service — orchestrates the LangGraph agent loop."""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from incidentiq.core.config import get_settings
from incidentiq.core.exceptions import InvestigationError, NotFoundError
from incidentiq.core.logging import get_logger
from incidentiq.db.models import (
    EvidenceItem,
    Hypothesis,
    Incident,
    IncidentStatus,
    InvestigationStep,
    StepType,
)
from incidentiq.schemas.investigations import InvestigationSummary

logger = get_logger(__name__)


class InvestigationAgentService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._settings = get_settings()

    async def run(self, incident_id: uuid.UUID) -> None:
        """
        Main investigation loop:
        1. Load incident
        2. Run LangGraph agent until conclusion or max steps
        3. Persist investigation steps and evidence
        4. Update incident status
        """
        incident = await self._load_incident(incident_id)
        incident.status = IncidentStatus.INVESTIGATING
        await self._db.flush()

        logger.info(
            "investigation_started",
            incident_id=str(incident_id),
            severity=incident.severity,
        )

        try:
            from incidentiq.agent.graph import get_investigation_graph

            graph = get_investigation_graph()
            initial_state = {
                "incident_id": str(incident_id),
                "incident_title": incident.title,
                "incident_description": incident.description,
                "incident_severity": incident.severity,
                "messages": [],
                "step_count": 0,
                "max_steps": self._settings.agent_max_iterations,
                "evidence_collected": [],
                "hypotheses": [],
                "concluded": False,
            }

            final_state = await graph.ainvoke(initial_state)
            await self._persist_steps(incident_id, final_state.get("messages", []))

            incident.status = IncidentStatus.MITIGATED
            logger.info(
                "investigation_completed",
                incident_id=str(incident_id),
                total_steps=final_state.get("step_count", 0),
            )

        except Exception as exc:
            logger.error("investigation_failed", incident_id=str(incident_id), error=str(exc))
            incident.status = IncidentStatus.OPEN
            raise InvestigationError(
                f"Investigation failed for incident {incident_id}: {exc}"
            ) from exc

        finally:
            await self._db.flush()

    async def get_summary(self, incident_id: uuid.UUID) -> InvestigationSummary:
        """Aggregate summary across steps, evidence, and hypotheses."""
        steps_result = await self._db.execute(
            select(func.count()).select_from(InvestigationStep).where(
                InvestigationStep.incident_id == incident_id
            )
        )
        total_steps = steps_result.scalar_one()

        tokens_result = await self._db.execute(
            select(func.coalesce(func.sum(InvestigationStep.tokens_used), 0)).where(
                InvestigationStep.incident_id == incident_id
            )
        )
        total_tokens = tokens_result.scalar_one()

        evidence_result = await self._db.execute(
            select(func.count()).select_from(EvidenceItem).where(
                EvidenceItem.incident_id == incident_id
            )
        )
        evidence_count = evidence_result.scalar_one()

        hypothesis_result = await self._db.execute(
            select(Hypothesis)
            .where(Hypothesis.incident_id == incident_id)
            .order_by(Hypothesis.confidence_score.desc())
            .limit(1)
        )
        top_hypothesis = hypothesis_result.scalar_one_or_none()

        hyp_count_result = await self._db.execute(
            select(func.count()).select_from(Hypothesis).where(
                Hypothesis.incident_id == incident_id
            )
        )
        hyp_count = hyp_count_result.scalar_one()

        incident = await self._load_incident(incident_id)
        return InvestigationSummary(
            incident_id=incident_id,
            total_steps=total_steps,
            total_tokens_used=total_tokens,
            evidence_count=evidence_count,
            hypothesis_count=hyp_count,
            top_hypothesis_confidence=top_hypothesis.confidence_score
            if top_hypothesis
            else None,
            status=incident.status,
        )

    async def _load_incident(self, incident_id: uuid.UUID) -> Incident:
        result = await self._db.execute(
            select(Incident).where(Incident.id == incident_id)
        )
        incident = result.scalar_one_or_none()
        if incident is None:
            raise NotFoundError(f"Incident {incident_id} not found")
        return incident

    async def _persist_steps(
        self, incident_id: uuid.UUID, messages: list[Any]
    ) -> None:
        """Convert LangGraph messages into InvestigationStep records."""
        from langchain_core.messages import AIMessage, ToolMessage

        step_number = 1
        for msg in messages:
            if isinstance(msg, AIMessage):
                step = InvestigationStep(
                    incident_id=incident_id,
                    step_number=step_number,
                    step_type=StepType.ANALYSIS,
                    content=msg.content or "(tool call)",
                    tool_used=msg.tool_calls[0]["name"] if msg.tool_calls else None,
                    tool_input=msg.tool_calls[0]["args"] if msg.tool_calls else None,
                    tokens_used=msg.usage_metadata.get("total_tokens")
                    if hasattr(msg, "usage_metadata") and msg.usage_metadata
                    else None,
                )
                self._db.add(step)
                step_number += 1
            elif isinstance(msg, ToolMessage):
                step = InvestigationStep(
                    incident_id=incident_id,
                    step_number=step_number,
                    step_type=StepType.TOOL_CALL,
                    content=msg.content,
                    tool_used=msg.name,
                    tool_output=msg.content,
                )
                self._db.add(step)
                step_number += 1

        await self._db.flush()
