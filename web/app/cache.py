"""Кеш готовых сводок в Redis: сначала смотрим в кеш, потом идём в банк."""
import json
import logging

from redis.exceptions import RedisError

from app import sessions

log = logging.getLogger("finance.cache")

TTL_SECONDS = 120


def make_key(user_id: str, month_key: str) -> str:
    # Пользователь в ключе обязателен, иначе клиенты увидят данные друг друга
    return f"cache:overview:{user_id}:{month_key}"


async def get(key: str) -> dict | None:
    try:
        raw = await sessions.redis_client.get(key)
    except RedisError:
        log.warning("Redis недоступен, читаем данные из банка")
        return None
    return json.loads(raw) if raw else None


async def put(key: str, value: dict) -> None:
    try:
        await sessions.redis_client.set(key, json.dumps(value), ex=TTL_SECONDS)
    except RedisError:
        log.warning("Redis недоступен, результат не сохранён в кеш")


async def forget(key: str) -> None:
    try:
        await sessions.redis_client.delete(key)
    except RedisError:
        log.warning("Redis недоступен, кеш не сброшен")