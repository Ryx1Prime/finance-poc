"""Тесты страниц кабинета: вход, выход и сводка."""
import asyncio
from urllib.parse import parse_qs, urlparse

from app import sessions
from app.main import rub, short_date
from tests.conftest import BANK_CALLS


def redis_keys():
    return asyncio.run(sessions.redis_client.keys("sess:*"))


def test_formatting():
    assert rub(-123456) == "−1 234,56 ₽"
    assert rub(15000000) == "150 000,00 ₽"
    assert short_date("2026-12-05") == "05.12"


def test_landing_is_public(client):
    r = client.get("/")
    assert r.status_code == 200 and "Войти" in r.text


def test_dashboard_requires_login(client):
    r = client.get("/dashboard")
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_login_goes_to_keycloak_with_pkce_and_scopes(client):
    r = client.get("/login")
    assert r.status_code == 302
    url = urlparse(r.headers["location"])
    query = parse_qs(url.query)
    assert url.netloc == "keycloak:8080"
    assert query["response_type"] == ["code"]
    assert query["client_id"] == ["finance-web"]
    assert query["code_challenge_method"] == ["S256"]
    assert "code_challenge" in query and "state" in query
    assert "accounts:read" in query["scope"][0] and "transactions:read" in query["scope"][0]
    assert query["redirect_uri"] == ["http://localhost:8000/callback"]


def test_callback_keeps_tokens_on_server_only(client):
    r = client.get("/callback?code=x&state=y")
    assert r.status_code == 303 and r.headers["location"] == "/dashboard"
    cookie = client.cookies.get("finance_session")
    assert cookie and "ACCESS.TOKEN" not in cookie and "ID.TOKEN" not in cookie
    assert len(redis_keys()) == 1


def test_dashboard_shows_summary_and_operations(logged_in):
    r = logged_in.get("/dashboard?month=2026-12")
    assert r.status_code == 200
    assert "Алиса Смирнова" in r.text and "Магнит" in r.text and "Декабрь 2026" in r.text
    # доходы 150 000, расходы 4 534,56 (перевод на накопления не считается)
    assert "150 000,00 ₽" in r.text and "4 534,56 ₽" in r.text
    assert all(c.headers["authorization"] == "Bearer ACCESS.TOKEN.VALUE" for c in BANK_CALLS)


def test_rejected_token_starts_login_again(logged_in):
    key = redis_keys()[0]
    asyncio.run(sessions.redis_client.set(
        key, '{"user_id":"u","name":"A","access_token":"EXPIRED","id_token":"i"}'
    ))
    r = logged_in.get("/dashboard")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert redis_keys() == []


def test_logout_ends_both_sessions(logged_in):
    r = logged_in.post("/logout")
    assert r.status_code == 303
    url = urlparse(r.headers["location"])
    query = parse_qs(url.query)
    assert url.path.endswith("/protocol/openid-connect/logout")
    assert query["id_token_hint"] == ["ID.TOKEN.VALUE"]
    assert query["post_logout_redirect_uri"] == ["http://localhost:8000/"]
    assert redis_keys() == []
    assert logged_in.get("/dashboard").headers["location"] == "/login"