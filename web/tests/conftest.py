"""Общие фикстуры тестов кабинета: заглушки банка, Keycloak и Redis."""
import fakeredis.aioredis
import httpx
import pytest
from fastapi.testclient import TestClient

from app import bank, sessions
from app.main import app
from app.oidc import oauth

CARD_ID = "22222222-2222-2222-2222-222222222222"
SAVINGS_ID = "33333333-3333-3333-3333-333333333333"

FAKE_TOKEN = {
    "access_token": "ACCESS.TOKEN.VALUE",
    "id_token": "ID.TOKEN.VALUE",
    "expires_in": 300,
    "userinfo": {
        "sub": "11111111-1111-1111-1111-111111111111",
        "name": "Алиса Смирнова",
        "preferred_username": "alice",
    },
}

CARD_TRANSACTIONS = [
    {"id": 1, "booked_on": "2026-12-05", "amount_kopecks": 15000000, "category": "Зарплата", "counterparty": "ООО «Работодатель»"},
    {"id": 2, "booked_on": "2026-12-03", "amount_kopecks": -123456, "category": "Продукты", "counterparty": "Магнит"},
    {"id": 3, "booked_on": "2026-12-02", "amount_kopecks": -250000, "category": "Продукты", "counterparty": "Лента"},
    {"id": 4, "booked_on": "2026-12-02", "amount_kopecks": -80000, "category": "Транспорт", "counterparty": "Метро"},
    {"id": 5, "booked_on": "2026-12-01", "amount_kopecks": -500000, "category": "Накопления", "counterparty": "Перевод на накопительный счёт"},
]
SAVINGS_TRANSACTIONS = [
    {"id": 6, "booked_on": "2026-12-01", "amount_kopecks": 500000, "category": "Накопления", "counterparty": "Перевод с карты"},
]

BANK_CALLS: list[httpx.Request] = []


def bank_handler(request: httpx.Request) -> httpx.Response:
    BANK_CALLS.append(request)
    if request.headers.get("authorization") != "Bearer ACCESS.TOKEN.VALUE":
        return httpx.Response(401, json={"detail": "bad token"})
    path = request.url.path
    if path == "/v1/accounts":
        return httpx.Response(200, json=[
            {"id": CARD_ID, "kind": "card", "currency": "RUB"},
            {"id": SAVINGS_ID, "kind": "savings", "currency": "RUB"},
        ])
    if path == f"/v1/accounts/{CARD_ID}/transactions":
        return httpx.Response(200, json=CARD_TRANSACTIONS)
    if path == f"/v1/accounts/{SAVINGS_ID}/transactions":
        return httpx.Response(200, json=SAVINGS_TRANSACTIONS)
    return httpx.Response(404)


@pytest.fixture()
def client(monkeypatch):
    BANK_CALLS.clear()
    monkeypatch.setattr(sessions, "redis_client", fakeredis.aioredis.FakeRedis(decode_responses=True))
    monkeypatch.setattr(bank, "transport", httpx.MockTransport(bank_handler))
    # «Паспорт» провайдера подставляем заранее, чтобы тесты не обращались к Keycloak
    oauth.keycloak.server_metadata.update({
        "_loaded_at": 1,
        "issuer": "http://keycloak:8080/realms/bank",
        "authorization_endpoint": "http://keycloak:8080/realms/bank/protocol/openid-connect/auth",
        "end_session_endpoint": "http://keycloak:8080/realms/bank/protocol/openid-connect/logout",
    })

    async def fake_exchange(request, **kwargs):
        return dict(FAKE_TOKEN)

    monkeypatch.setattr(oauth.keycloak, "authorize_access_token", fake_exchange)
    return TestClient(app, follow_redirects=False)


@pytest.fixture()
def logged_in(client):
    client.get("/callback?code=x&state=y")
    return client