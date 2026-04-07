"""LangChain tools available to the investigation agent."""

from typing import Any

from langchain.tools import StructuredTool
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Input schemas
# ---------------------------------------------------------------------------


class LogQueryInput(BaseModel):
    service: str = Field(..., description="Service name to query logs for")
    start_time: str = Field(..., description="ISO-8601 start time")
    end_time: str = Field(..., description="ISO-8601 end time")
    filter_expr: str = Field("", description="Optional filter expression (e.g. 'level=error')")


class MetricQueryInput(BaseModel):
    metric_name: str = Field(..., description="Metric to fetch (e.g. 'error_rate', 'p99_latency')")
    service: str = Field(..., description="Service name")
    start_time: str = Field(..., description="ISO-8601 start time")
    end_time: str = Field(..., description="ISO-8601 end time")
    aggregation: str = Field("avg", description="Aggregation function: avg, max, min, sum")


class DeploymentHistoryInput(BaseModel):
    service: str = Field(..., description="Service name")
    hours_back: int = Field(24, description="How many hours back to look for deployments")


class SimilarIncidentSearchInput(BaseModel):
    query: str = Field(..., description="Semantic description to search for similar past incidents")
    top_k: int = Field(5, description="Number of similar incidents to return")


class RunbookLookupInput(BaseModel):
    keywords: list[str] = Field(..., description="Keywords to search the runbook index")


# ---------------------------------------------------------------------------
# Tool implementations (stubs — wire to real data sources)
# ---------------------------------------------------------------------------


async def query_logs(
    service: str, start_time: str, end_time: str, filter_expr: str = ""
) -> str:
    """Stub: query log aggregation system (e.g., Loki, Datadog, CloudWatch)."""
    return (
        f"[STUB] Log query for {service} between {start_time} and {end_time} "
        f"with filter '{filter_expr}'. Implement with your log backend."
    )


async def query_metrics(
    metric_name: str, service: str, start_time: str, end_time: str, aggregation: str = "avg"
) -> str:
    """Stub: query metrics backend (e.g., Prometheus, Datadog)."""
    return (
        f"[STUB] Metric '{metric_name}' for {service} "
        f"({aggregation}) between {start_time} and {end_time}. "
        "Implement with your metrics backend."
    )


async def get_deployment_history(service: str, hours_back: int = 24) -> str:
    """Stub: fetch recent deployment history."""
    return (
        f"[STUB] Deployment history for {service} in the last {hours_back}h. "
        "Implement with your CI/CD system."
    )


async def search_similar_incidents(query: str, top_k: int = 5) -> str:
    """Semantic search over past incidents in the knowledge base."""
    # Real implementation calls KnowledgeBaseService
    return (
        f"[STUB] Similarity search for: '{query}' (top {top_k}). "
        "Wire to KnowledgeBaseService.search_similar_incidents()."
    )


async def lookup_runbook(keywords: list[str]) -> str:
    """Stub: search internal runbooks."""
    return f"[STUB] Runbook search for keywords: {keywords}. Implement with your docs system."


# ---------------------------------------------------------------------------
# Tool registry
# ---------------------------------------------------------------------------


def get_investigation_tools() -> list[StructuredTool]:
    return [
        StructuredTool.from_function(
            coroutine=query_logs,
            name="query_logs",
            description="Search service logs for errors and anomalies in a time range.",
            args_schema=LogQueryInput,
        ),
        StructuredTool.from_function(
            coroutine=query_metrics,
            name="query_metrics",
            description="Retrieve aggregated metrics for a service in a time range.",
            args_schema=MetricQueryInput,
        ),
        StructuredTool.from_function(
            coroutine=get_deployment_history,
            name="get_deployment_history",
            description="Get recent deployment events for a service.",
            args_schema=DeploymentHistoryInput,
        ),
        StructuredTool.from_function(
            coroutine=search_similar_incidents,
            name="search_similar_incidents",
            description="Semantically search past incidents for similar root causes.",
            args_schema=SimilarIncidentSearchInput,
        ),
        StructuredTool.from_function(
            coroutine=lookup_runbook,
            name="lookup_runbook",
            description="Search runbooks for known remediation procedures.",
            args_schema=RunbookLookupInput,
        ),
    ]
