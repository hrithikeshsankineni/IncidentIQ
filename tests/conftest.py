"""Shared pytest fixtures."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Generator
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from incidentiq.api.main import create_app
from incidentiq.api.deps import get_db_session
from incidentiq.db.models import Base

# ---------------------------------------------------------------------------
# In-memory SQLite for tests (no Postgres required)
# ---------------------------------------------------------------------------

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def test_engine() -> AsyncGenerator[Any, None]:
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        # pgvector vector type not available in SQLite — skip vector columns
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine: Any) -> AsyncGenerator[AsyncSession, None]:
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db_session] = override_get_db

    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac


# ---------------------------------------------------------------------------
# Common test data
# ---------------------------------------------------------------------------


@pytest.fixture
def incident_payload() -> dict[str, Any]:
    return {
        "title": "API Gateway returning 503 errors",
        "description": (
            "Since 14:32 UTC the API gateway has been returning 503 errors at 40% rate. "
            "Deployment of auth-service v2.3.1 was pushed at 14:28 UTC."
        ),
        "severity": "sev1",
        "affected_systems": ["api-gateway", "auth-service"],
        "tags": ["api", "auth"],
    }


@pytest.fixture
def mock_openai() -> Generator[AsyncMock, None, None]:
    """Patch OpenAI so tests don't require a real API key."""
    with patch("openai.AsyncOpenAI") as mock:
        instance = mock.return_value
        instance.embeddings.create = AsyncMock(
            return_value=AsyncMock(
                data=[AsyncMock(embedding=[0.1] * 1536)]
            )
        )
        instance.chat.completions.create = AsyncMock(
            return_value=AsyncMock(
                choices=[
                    AsyncMock(
                        message=AsyncMock(
                            content=(
                                "HYPOTHESIS [1]:\n"
                                "Description: Auth service deployment caused regression\n"
                                "Rationale: Deployment coincides with incident start time\n"
                                "Confidence: 0.85\n\n"
                                "HYPOTHESIS [2]:\n"
                                "Description: Database connection timeout\n"
                                "Rationale: High error rate suggests backend unavailability\n"
                                "Confidence: 0.45\n"
                            )
                        )
                    )
                ]
            )
        )
        yield instance
