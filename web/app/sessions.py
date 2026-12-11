"""Серверные сессии в Redis: токены хранятся здесь и в браузер не попадают."""
import json
import secrets

import redis.asyncio as aioredis

from app.config import settings

redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)


async def create(data: dict, ttl: int) -> str:
    sid = secrets.token_urlsafe(32)  # случайный номер сессии, угадать его нельзя
    await redis_client.set(f"sess:{sid}", json.dumps(data), ex=ttl)
    return sid


async def load(sid: str) -> dict | None:
    raw = await redis_client.get(f"sess:{sid}")
    return json.loads(raw) if raw else None


async def delete(sid: str) -> None:
    await redis_client.delete(f"sess:{sid}")