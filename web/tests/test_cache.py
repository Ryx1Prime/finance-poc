"""Тесты кеша сводок в Redis."""
import asyncio
import json

from redis.exceptions import ConnectionError as RedisConnectionError

from app import cache, sessions
from tests.conftest import BANK_CALLS


def run(coro):
    return asyncio.run(coro)


def test_key_contains_user_and_month():
    assert cache.make_key("alice-id", "2026-12") == "cache:overview:alice-id:2026-12"
    assert cache.make_key("alice-id", "2026-12") != cache.make_key("bob-id", "2026-12")


def test_second_request_is_served_from_cache(logged_in):
    first = logged_in.get("/dashboard?month=2026-12")
    calls_after_first = len(BANK_CALLS)
    second = logged_in.get("/dashboard?month=2026-12")
    assert "Данные получены из банка" in first.text
    assert "Данные из кеша" in second.text
    assert calls_after_first == 3          # список счетов + операции двух счетов
    assert len(BANK_CALLS) == calls_after_first  # банк повторно не вызывался
    assert "Магнит" in second.text         # содержимое то же самое


def test_cache_entry_has_expiry(logged_in):
    logged_in.get("/dashboard?month=2026-12")
    keys = run(sessions.redis_client.keys("cache:*"))
    assert len(keys) == 1
    ttl = run(sessions.redis_client.ttl(keys[0]))
    assert 0 < ttl <= cache.TTL_SECONDS


def test_months_are_cached_separately(logged_in):
    logged_in.get("/dashboard?month=2026-12")
    logged_in.get("/dashboard?month=2026-11")
    assert len(run(sessions.redis_client.keys("cache:*"))) == 2


def test_user_never_sees_foreign_cache(logged_in):
    foreign = {"transactions": [{"date": "2026-12-01", "counterparty": "ЧУЖАЯ-ПОКУПКА", "category": "Секрет",
                                 "account": "Карта", "amount_kopecks": -100}],
               "income": 0, "expenses": 100, "balance": -100, "categories": []}
    run(sessions.redis_client.set(cache.make_key("someone-else", "2026-12"), json.dumps(foreign)))
    r = logged_in.get("/dashboard?month=2026-12")
    assert "ЧУЖАЯ-ПОКУПКА" not in r.text and "Магнит" in r.text


def test_refresh_clears_cache(logged_in):
    logged_in.get("/dashboard?month=2026-12")
    calls = len(BANK_CALLS)
    r = logged_in.post("/refresh?month=2026-12")
    assert r.status_code == 303 and r.headers["location"] == "/dashboard?month=2026-12"
    again = logged_in.get("/dashboard?month=2026-12")
    assert "Данные получены из банка" in again.text
    assert len(BANK_CALLS) == calls + 3


def test_refresh_requires_login(client):
    r = client.post("/refresh?month=2026-12")
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_cache_failure_does_not_break_page(client, monkeypatch):
    class BrokenRedis:
        async def get(self, *args, **kwargs):
            raise RedisConnectionError("down")

        async def set(self, *args, **kwargs):
            raise RedisConnectionError("down")

    monkeypatch.setattr(sessions, "redis_client", BrokenRedis())
    assert run(cache.get("cache:x")) is None
    run(cache.put("cache:x", {"a": 1}))  # исключения быть не должно