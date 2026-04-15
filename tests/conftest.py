"""Shared pytest fixtures."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncGenerator, Generator
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

# ---------------------------------------------------------------------------
# Inject test environment BEFORE any app imports so Settings() validation
# does not fail when no real .env is present or has placeholder values.
# ---------------------------------------------------------------------------
os.environ["SECRET_KEY"] = "test-secret-key-minimum-32-chars!!"
os.environ["GROQ_API_KEY"] = "gsk-test-placeholder-key-not-real-xxxxx"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["CELERY_BROKER_URL"] = "redis://localhost:6379/1"
os.environ["CELERY_RESULT_BACKEND"] = "redis://localhost:6379/2"

# Clear the settings cache so the overrides above take effect
from incidentiq.core.config import get_settings  # noqa: E402

get_settings.cache_clear()
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from incidentiq.api.main import create_app  # noqa: E402
from incidentiq.db.models import Base  # noqa: E402
from incidentiq.db.session import get_db_session  # noqa: E402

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

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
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
            return_value=AsyncMock(data=[AsyncMock(embedding=[0.1] * 384)])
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
