"""Hypothesis management router."""

import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from incidentiq.api.deps import DBSession
from incidentiq.core.logging import get_logger
from incidentiq.db.models import Hypothesis
from incidentiq.schemas.hypotheses import (
    HypothesisCreate,
    HypothesisRankResponse,
    HypothesisResponse,
    HypothesisUpdate,
)
from incidentiq.services.hypothesis_engine import HypothesisEngine

router = APIRouter(prefix="/incidents/{incident_id}/hypotheses", tags=["hypotheses"])
logger = get_logger(__name__)


@router.get("/", response_model=HypothesisRankResponse)
async def list_hypotheses(
    incident_id: uuid.UUID, db: DBSession
) -> HypothesisRankResponse:
    """Return hypotheses ranked by confidence score."""
    result = await db.execute(
        select(Hypothesis)
        .where(Hypothesis.incident_id == incident_id)
        .order_by(Hypothesis.confidence_score.desc())
    )
    hypotheses = result.scalars().all()
    return HypothesisRankResponse(
        hypotheses=[HypothesisResponse.model_validate(h) for h in hypotheses]
    )


@router.post("/generate", response_model=list[HypothesisResponse])
async def generate_hypotheses(incident_id: uuid.UUID, db: DBSession) -> list[HypothesisResponse]:
    """Use LLM to generate new hypotheses from current evidence."""
    engine = HypothesisEngine(db)
    hypotheses = await engine.generate(incident_id)
    logger.info("hypotheses_generated", incident_id=str(incident_id), count=len(hypotheses))
    return [HypothesisResponse.model_validate(h) for h in hypotheses]


@router.patch("/{hypothesis_id}", response_model=HypothesisResponse)
async def update_hypothesis(
    incident_id: uuid.UUID,
    hypothesis_id: uuid.UUID,
    payload: HypothesisUpdate,
    db: DBSession,
) -> HypothesisResponse:
    """Update hypothesis status or confidence."""
    result = await db.execute(
        select(Hypothesis).where(
            Hypothesis.id == hypothesis_id,
            Hypothesis.incident_id == incident_id,
        )
    )
    hypothesis = result.scalar_one_or_none()
    if hypothesis is None:
        raise HTTPException(status_code=404, detail="Hypothesis not found")

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(hypothesis, field, value)

    await db.flush()
    await db.refresh(hypothesis)
    return HypothesisResponse.model_validate(hypothesis)
