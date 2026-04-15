"""Knowledge base service — fastembed (ONNX, local, zero cost) + pgvector search."""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from incidentiq.core.config import get_settings
from incidentiq.core.exceptions import EmbeddingError, KnowledgeBaseError
from incidentiq.core.logging import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Singleton embedding model — loaded once, reused across all requests.
# fastembed uses ONNX runtime (no PyTorch), downloads model on first call (~50MB).
# all-MiniLM-L6-v2 → 384-dim vectors, fast on CPU.
# ---------------------------------------------------------------------------
_embedding_model: Any = None


def _get_embedding_model() -> Any:
    global _embedding_model
    if _embedding_model is None:
        try:
            from fastembed import TextEmbedding

            settings = get_settings()
            _embedding_model = TextEmbedding(model_name=settings.embedding_model)
            logger.info("embedding_model_loaded", model=settings.embedding_model)
        except Exception as exc:
            raise EmbeddingError(f"Failed to load fastembed model: {exc}") from exc
    return _embedding_model


class KnowledgeBaseService:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._settings = get_settings()

    def embed_text_sync(self, input_text: str) -> list[float]:
        """Generate a 384-dim embedding using fastembed (ONNX, CPU-native)."""
        try:
            model = _get_embedding_model()
            # fastembed.embed() returns a generator of numpy arrays
            vectors = list(model.embed([input_text]))
            return cast(list[float], vectors[0].tolist())
        except Exception as exc:
            raise EmbeddingError(f"Embedding generation failed: {exc}") from exc

    async def embed_text(self, input_text: str) -> list[float]:
        """Async wrapper — runs fastembed in a thread so the event loop stays free."""
        import asyncio

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.embed_text_sync, input_text)

    async def search_similar_incidents(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        similarity_threshold: float = 0.6,
    ) -> list[dict[str, Any]]:
        """
        Cosine-similarity search over past_incidents using pgvector <=> operator.
        Returns up to top_k results above similarity_threshold.
        """
        try:
            # Cast the embedding param explicitly — avoids SQLAlchemy confusing
            # :param_name with PostgreSQL's ::type cast syntax.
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
                    1 - (embedding <=> cast(:query_embedding as vector)) AS similarity
                FROM past_incidents
                WHERE embedding IS NOT NULL
                    AND 1 - (embedding <=> cast(:query_embedding as vector)) >= :threshold
                ORDER BY embedding <=> cast(:query_embedding as vector)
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
        """Copy a resolved incident to past_incidents for future KB search (stub)."""
        logger.info(
            "past_incident_pending", incident_id=incident_id, note="ETL not yet implemented"
        )
