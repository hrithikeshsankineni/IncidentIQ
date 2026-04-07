"""FastAPI dependency injection."""

from typing import Annotated

import redis.asyncio as aioredis
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from incidentiq.core.config import Settings, get_settings
from incidentiq.db.session import get_db_session

# Type aliases for cleaner dependency declarations
DBSession = Annotated[AsyncSession, Depends(get_db_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]

_redis_client: aioredis.Redis | None = None  # type: ignore[type-arg]


async def get_redis() -> aioredis.Redis:  # type: ignore[type-arg]
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = aioredis.from_url(
            str(settings.redis_url), encoding="utf-8", decode_responses=True
        )
    return _redis_client


RedisClient = Annotated[aioredis.Redis, Depends(get_redis)]  # type: ignore[type-arg]
