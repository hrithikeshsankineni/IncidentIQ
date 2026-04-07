"""Domain exceptions for IncidentIQ."""

from typing import Any


class IncidentIQError(Exception):
    """Base exception for all domain errors."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(IncidentIQError):
    """Resource not found."""


class ConflictError(IncidentIQError):
    """Resource already exists or state conflict."""


class ValidationError(IncidentIQError):
    """Input validation failed."""


class InvestigationError(IncidentIQError):
    """Error during incident investigation."""


class HypothesisError(IncidentIQError):
    """Error in hypothesis generation/scoring."""


class KnowledgeBaseError(IncidentIQError):
    """Error querying the knowledge base."""


class EmbeddingError(IncidentIQError):
    """Error generating embeddings."""


class AgentError(IncidentIQError):
    """LLM agent execution error."""

    def __init__(
        self,
        message: str,
        details: dict[str, Any] | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message, details)
        self.retryable = retryable
