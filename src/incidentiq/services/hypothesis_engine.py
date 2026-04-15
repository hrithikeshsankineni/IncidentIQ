"""Hypothesis generation and scoring engine — powered by Groq (free tier)."""

import re
import uuid
from typing import cast

from groq import AsyncGroq
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from incidentiq.agent.prompts import HYPOTHESIS_GENERATION_PROMPT
from incidentiq.core.config import get_settings
from incidentiq.core.exceptions import HypothesisError, NotFoundError
from incidentiq.core.logging import get_logger
from incidentiq.db.models import EvidenceItem, Hypothesis, Incident
from incidentiq.services.knowledge_base import KnowledgeBaseService

logger = get_logger(__name__)


class HypothesisEngine:
    def __init__(self, db: AsyncSession, num_hypotheses: int = 3) -> None:
        self._db = db
        self._num_hypotheses = num_hypotheses
        self._settings = get_settings()
        self._kb = KnowledgeBaseService(db)

    async def generate(self, incident_id: uuid.UUID) -> list[Hypothesis]:
        """
        Generate hypotheses for an incident using Groq LLM + KB context:
        1. Load incident + current evidence
        2. Search knowledge base for similar past incidents
        3. Call Groq to generate ranked hypotheses
        4. Parse and persist
        """
        incident = await self._load_incident(incident_id)
        evidence_summary = await self._build_evidence_summary(incident_id)
        past_incidents_summary = await self._fetch_similar_incidents(incident)

        prompt = HYPOTHESIS_GENERATION_PROMPT.format(
            title=incident.title,
            severity=incident.severity,
            description=incident.description,
            evidence_summary=evidence_summary or "No evidence collected yet.",
            past_incidents_summary=past_incidents_summary or "No similar past incidents found.",
            num_hypotheses=self._num_hypotheses,
        )

        raw_hypotheses = await self._call_groq(prompt)
        hypotheses = self._parse_hypotheses(raw_hypotheses, incident_id)

        for h in hypotheses:
            self._db.add(h)
        await self._db.flush()

        logger.info(
            "hypotheses_generated",
            incident_id=str(incident_id),
            count=len(hypotheses),
        )
        return hypotheses

    async def rescore(self, hypothesis_id: uuid.UUID, new_evidence: str) -> Hypothesis:
        """Rescore a hypothesis given new evidence (stub for future implementation)."""
        result = await self._db.execute(select(Hypothesis).where(Hypothesis.id == hypothesis_id))
        hypothesis = result.scalar_one_or_none()
        if hypothesis is None:
            raise NotFoundError(f"Hypothesis {hypothesis_id} not found")
        logger.info("hypothesis_rescore_stub", hypothesis_id=str(hypothesis_id))
        return cast(Hypothesis, hypothesis)

    # ---------------------------------------------------------------------------
    # Private helpers
    # ---------------------------------------------------------------------------

    async def _load_incident(self, incident_id: uuid.UUID) -> Incident:
        result = await self._db.execute(select(Incident).where(Incident.id == incident_id))
        incident = result.scalar_one_or_none()
        if incident is None:
            raise NotFoundError(f"Incident {incident_id} not found")
        return cast(Incident, incident)

    async def _build_evidence_summary(self, incident_id: uuid.UUID) -> str:
        result = await self._db.execute(
            select(EvidenceItem)
            .where(EvidenceItem.incident_id == incident_id)
            .order_by(EvidenceItem.created_at)
            .limit(20)
        )
        items = result.scalars().all()
        if not items:
            return ""
        return "\n".join(f"- [{e.source}] {e.content[:200]}" for e in items)

    async def _fetch_similar_incidents(self, incident: Incident) -> str:
        if incident.embedding is None:
            return ""
        try:
            # Use a nested savepoint so a search failure never aborts the outer
            # transaction that will later persist the hypotheses.
            async with self._db.begin_nested():
                similar = await self._kb.search_similar_incidents(incident.embedding, top_k=3)
            if not similar:
                return ""
            return "\n".join(
                f"- {s['title']} (similarity: {s['similarity']:.2f}): {s['root_cause']}"
                for s in similar
            )
        except Exception as exc:
            logger.warning("kb_search_failed", error=str(exc))
            return ""

    async def _call_groq(self, prompt: str) -> str:
        client = AsyncGroq(api_key=self._settings.groq_api_key)
        response = await client.chat.completions.create(
            model=self._settings.groq_model,
            temperature=self._settings.agent_temperature,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=3000,
        )
        return response.choices[0].message.content or ""

    def _parse_hypotheses(self, raw: str, incident_id: uuid.UUID) -> list[Hypothesis]:
        """Parse structured LLM output into Hypothesis ORM objects.

        Handles both formats the model may return:
          - HYPOTHESIS [1]:  (prompted format)
          - HYPOTHESIS 1:    (model occasionally drops brackets)
        """
        hypotheses: list[Hypothesis] = []
        # Match "HYPOTHESIS [N]:" or "HYPOTHESIS N:" — both are valid
        blocks = re.split(r"HYPOTHESIS\s*\[?\d+\]?\s*:", raw, flags=re.IGNORECASE)

        for block in blocks[1:]:  # skip preamble before first hypothesis
            desc_match = re.search(r"Description:\s*(.+?)(?=Rationale:|$)", block, re.DOTALL)
            rat_match = re.search(r"Rationale:\s*(.+?)(?=Confidence:|$)", block, re.DOTALL)
            conf_match = re.search(r"Confidence:\s*([\d.]+)", block)

            if not desc_match:
                continue

            description = desc_match.group(1).strip()
            rationale = rat_match.group(1).strip() if rat_match else "See description."
            confidence = float(conf_match.group(1)) if conf_match else 0.5
            confidence = max(0.0, min(1.0, confidence))

            hypotheses.append(
                Hypothesis(
                    incident_id=incident_id,
                    description=description,
                    rationale=rationale,
                    confidence_score=confidence,
                )
            )

        if not hypotheses:
            raise HypothesisError("LLM returned no parseable hypotheses", {"raw": raw[:500]})

        return sorted(hypotheses, key=lambda h: h.confidence_score, reverse=True)
