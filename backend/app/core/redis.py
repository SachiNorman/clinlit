"""Async Redis client factory. Used later by rate limiters and Dramatiq."""

import redis.asyncio as aioredis

from app.core.settings import get_settings

_client: aioredis.Redis | None = None


def init_redis() -> None:
    global _client
    _client = aioredis.from_url(get_settings().redis_url, decode_responses=True)


async def shutdown_redis() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def get_redis() -> aioredis.Redis:
    if _client is None:
        raise RuntimeError("Redis not initialized — call init_redis() at startup")
    return _client
