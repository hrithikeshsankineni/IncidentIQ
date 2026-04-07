"""Knowledge base service — pgvector similarity search over past incidents."""

from typing import Any

import numpy as np
from openai import AsyncOpenAI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from incidentiq.core.config import get_settings
from incidentiq.core.exceptions import EmbeddingError, KnowledgeBaseError
from incidentiq.core.logging import get_logger
from incidentiq.db.models import PastIncident

logger = get_logger(__name__)

_openai_client: AsyncOpenAI | None = None


def _get_openai() -> AsyncOpenAI:
    global _openai_client
    if _openai_client is None:
        settings = get_settings()
        _openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
    return _openai_client


class KnowledgeBaseService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._settings = get_settings()

    async def embed_text(self, text: str) -> list[float]:
        """Generate an embedding vector for the given text."""
        try:
            client = _get_openai()
            response = await client.embeddings.create(
                input=text,
                model=self._settings.openai_embedding_model,
                dimensions=self._settings.openai_embedding_dimensions,
            )
            return response.data[0].embedding
        except Exception as exc:
            raise EmbeddingError(f"Failed to generate embedding: {exc}") from exc

    async def search_similar_incidents(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        similarity_threshold: float = 0.7,
    ) -> list[dict[str, Any]]:
        """
        cosine-similarity search over past_incidents using pgvector.

        Returns top_k results above the similarity threshold, sorted by
        descending similarity.
        """
        try:
            # pgvector cosine distance: 1 - (a <=> b)
            stmt = text(
                """
                SELECT
                    id,
                    title,
                    description,
                    root_cause,
                    resolution,
                    tags,
                    severity,
                    resolution_time_minutes,
                    1 - (embedding <=> :query_embedding::vector) AS similarity
                FROM past_incidents
                WHERE embedding IS NOT NULL
                    AND 1 - (embedding <=> :query_embedding::vector) >= :threshold
                ORDER BY embedding <=> :query_embedding::vector
                LIMIT :top_k
                """
            )
            result = await self._db.execute(
                stmt,
                {
                    "query_embedding": str(query_embedding),
                    "threshold": similarity_threshold,
                    "top_k": top_k,
                },
            )
            rows = result.mappings().all()
            return [dict(row) for row in rows]
        except Exception as exc:
            raise KnowledgeBaseError(f"Similarity search failed: {exc}") from exc

    async def add_resolved_incident(self, incident_id: str, resolution: str) -> None:
        """
        After an incident is resolved, copy it to past_incidents for future
        similarity search.  Stub — implement full ETL as needed.
        """
        logger.info(
            "past_incident_pending", incident_id=incident_id, note="ETL not yet implemented"
        )
